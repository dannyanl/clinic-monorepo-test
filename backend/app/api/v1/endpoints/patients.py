from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.security import hash_password
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, PatientClinicMembership, RefreshToken, Tenant, User
from app.services.patient_identity_service import ensure_patient_clinic_memberships
from app.schemas import AppointmentOut, PatientCreate, PatientOut, PatientUpdate
from app.services.saas_billing_service import assert_plan_limit

router = APIRouter()


def _to_out(p: Patient, *, include_clinical: bool = True) -> PatientOut:
    return PatientOut(
        id=p.id, user_id=p.user_id, dni=p.dni if include_clinical else None,
        country_code=p.country_code,
        identity_country_code=p.identity_country_code if include_clinical else None,
        birth_date=p.birth_date,
        blood_type=p.blood_type if include_clinical else None,
        allergies=p.allergies if include_clinical else None,
        notes=p.notes if include_clinical else None,
        full_name=p.user.full_name, email=p.user.email, phone=p.user.phone,
    )


def _clinical_visible_in_active_clinic(p: Patient, user: User) -> bool:
    # Patient accounts can switch active clinics without changing their
    # demographic home. Clinical details remain visible only in that home
    # clinic context; linking another network never imports clinical data.
    active_tenant_id = (
        getattr(user, "active_tenant_id", None) or user.tenant_id
        if user.role == Role.PATIENT else user.tenant_id
    )
    return p.tenant_id == active_tenant_id


def _guard_patient(p: Patient, user: User, db: Session) -> None:
    """Raise 403 if patient doesn't belong to user's clinic chain or to the patient themselves."""
    if (p.deleted_at is not None or not p.user or p.user.deleted_at is not None):
        raise HTTPException(404, "Patient not found")
    if user.role == Role.SUPERADMIN:
        block_superadmin_phi(user)
    membership = db.query(PatientClinicMembership.id).filter(
        PatientClinicMembership.patient_id == p.id,
        PatientClinicMembership.tenant_id == user.tenant_id,
        PatientClinicMembership.status == "active",
    ).first()
    if user.role == Role.PATIENT:
        if p.user_id != user.id or not membership:
            raise HTTPException(403, "Forbidden")
    else:
        assert_own_tenant(user, user.tenant_id, db)
        if not membership:
            raise HTTPException(404, "Patient not found")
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
                Appointment.tenant_id == user.tenant_id,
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
    query = query.join(
        PatientClinicMembership,
        PatientClinicMembership.patient_id == Patient.id,
    ).filter(
        PatientClinicMembership.tenant_id.in_(tenant_scope_ids(me, db)),
        PatientClinicMembership.status == "active",
        Patient.user.has(User.deleted_at.is_(None)),
    ).distinct()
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
            {"patient_id": patient.id, "tenant_id": me.tenant_id, "resource_id": patient.id}
            for patient in patients
        ],
        request=request,
    )
    return [_to_out(p, include_clinical=_clinical_visible_in_active_clinic(p, me)) for p in patients]


@router.get("/me", response_model=PatientOut)
def get_me_patient(request: Request, db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.query(Patient).options(joinedload(Patient.user)).filter(
        Patient.user_id == me.id,
        Patient.deleted_at.is_(None),
    ).first()
    if not p:
        raise HTTPException(404, "Not a patient")
    log_phi(db, user_id=me.id, patient_id=p.id, action="read",
            resource="patient", resource_id=p.id, tenant_id=me.tenant_id, request=request)
    return _to_out(p, include_clinical=_clinical_visible_in_active_clinic(p, me))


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
            resource="patient", resource_id=p.id, tenant_id=me.tenant_id, request=request)
    return _to_out(p, include_clinical=_clinical_visible_in_active_clinic(p, me))


@router.post("/", response_model=PatientOut, status_code=201,
             dependencies=[Depends(require_permission("patients", "write",
                            Role.ADMIN, Role.RECEPTIONIST))])
def create_patient(payload: PatientCreate, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    if me.tenant_id is None:
        raise HTTPException(403, "Clinic membership required")
    assert_plan_limit(db, me.tenant_id, "patients")
    normalized_email = str(payload.email).strip().lower()
    if payload.dni and payload.identity_country_code:
        possible_duplicate = db.query(Patient).join(User).filter(
            func.lower(Patient.dni) == payload.dni.strip().lower(),
            func.upper(Patient.identity_country_code) == payload.identity_country_code.strip().upper(),
            Patient.deleted_at.is_(None),
            User.deleted_at.is_(None),
        ).first()
        if possible_duplicate and possible_duplicate.user.email.lower() != normalized_email:
            raise HTTPException(
                409,
                "Possible existing patient identity. The patient must recover and use the existing account instead of creating another one.",
            )
    existing_user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if existing_user:
        if existing_user.role == Role.PATIENT and existing_user.deleted_at is None:
            existing_patient = db.query(Patient).filter(
                Patient.user_id == existing_user.id, Patient.deleted_at.is_(None)
            ).first()
            home_tenant = db.get(Tenant, existing_patient.tenant_id) if existing_patient and existing_patient.tenant_id else None
            current_tenant = db.get(Tenant, me.tenant_id)
            if existing_patient:
                membership = db.query(PatientClinicMembership).filter(
                    PatientClinicMembership.patient_id == existing_patient.id,
                    PatientClinicMembership.tenant_id == me.tenant_id,
                ).first()
                if membership and membership.status == "active":
                    raise HTTPException(409, "Patient is already registered in this clinic")
                if (home_tenant and current_tenant and home_tenant.network_id is not None
                        and home_tenant.network_id == current_tenant.network_id):
                    if membership:
                        membership.status = "active"
                        membership.revoked_at = None
                        membership.source = "home" if existing_patient.tenant_id == me.tenant_id else "network"
                    else:
                        membership = PatientClinicMembership(
                            patient_id=existing_patient.id,
                            tenant_id=me.tenant_id,
                            status="active",
                            source="home" if existing_patient.tenant_id == me.tenant_id else "network",
                            is_primary=(existing_patient.tenant_id == me.tenant_id),
                        )
                        db.add(membership)
                    if existing_patient.tenant_id == me.tenant_id:
                        membership.is_primary = True
                    db.commit()
                    db.refresh(existing_patient)
                    return _to_out(existing_patient, include_clinical=False)
        raise HTTPException(409, "Email in use. If this is an existing patient, they must link the clinic from their profile.")
    user = User(
        email=payload.email, full_name=payload.full_name, phone=payload.phone,
        hashed_password=hash_password(payload.password), role=Role.PATIENT,
        tenant_id=me.tenant_id, active_tenant_id=me.tenant_id,
    )
    db.add(user); db.flush()
    p = Patient(
        user_id=user.id, tenant_id=me.tenant_id,
        dni=payload.dni.strip() if payload.dni else None,
        country_code=payload.country_code.strip().upper() if payload.country_code else None,
        identity_country_code=payload.identity_country_code.strip().upper() if payload.identity_country_code else None,
        birth_date=payload.birth_date,
        blood_type=payload.blood_type, allergies=payload.allergies, notes=payload.notes,
    )
    db.add(p)
    db.flush()
    home_tenant = db.get(Tenant, me.tenant_id)
    if home_tenant:
        ensure_patient_clinic_memberships(db, p, home_tenant)
    log_phi(db, user_id=me.id, patient_id=p.id, action="create",
            resource="patient", resource_id=p.id, tenant_id=me.tenant_id, request=request)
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
    if me.role != Role.PATIENT and p.tenant_id != me.tenant_id:
        raise HTTPException(403, "Shared patient demographics can only be changed by the patient or home clinic")
    if "dni" in data:
        data["dni"] = data["dni"].strip() if data["dni"] else None
    if "identity_country_code" in data:
        data["identity_country_code"] = data["identity_country_code"].strip().upper() if data["identity_country_code"] else None
    candidate_dni = data.get("dni", p.dni)
    candidate_country = data.get("identity_country_code", p.identity_country_code)
    if candidate_dni and candidate_country:
        duplicate = db.query(Patient.id).filter(
            Patient.id != p.id,
            Patient.deleted_at.is_(None),
            func.lower(Patient.dni) == candidate_dni.lower(),
            func.upper(Patient.identity_country_code) == candidate_country.upper(),
        ).first()
        if duplicate:
            raise HTTPException(409, "Another patient already uses this document number for the issuing country")
    for k in ("full_name", "phone"):
        if k in data:
            setattr(p.user, k, data.pop(k))
    for k, v in data.items():
        setattr(p, k, v)
    log_phi(db, user_id=me.id, patient_id=p.id, action="update",
            resource="patient", resource_id=p.id, tenant_id=me.tenant_id, request=request)
    db.refresh(p)
    return _to_out(p, include_clinical=_clinical_visible_in_active_clinic(p, me))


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
        resource="patient_history", resource_id=p.id, tenant_id=me.tenant_id, request=request,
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
    assert_own_tenant(me, me.tenant_id, db)
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    membership = db.query(PatientClinicMembership).filter(
        PatientClinicMembership.patient_id == p.id,
        PatientClinicMembership.tenant_id == me.tenant_id,
        PatientClinicMembership.status == "active",
    ).with_for_update().first()
    if not membership:
        raise HTTPException(404, "Patient membership not found")
    membership.status = "revoked"
    membership.revoked_at = now
    remaining = db.query(PatientClinicMembership.id).filter(
        PatientClinicMembership.patient_id == p.id,
        PatientClinicMembership.status == "active",
        PatientClinicMembership.tenant_id != me.tenant_id,
    ).first()
    if p.user:
        if not remaining:
            p.deleted_at = now
            p.user.deleted_at = now
            p.user.is_active = False
        if not remaining or p.user.active_tenant_id == me.tenant_id:
            if remaining:
                fallback = db.query(PatientClinicMembership).join(
                    Tenant, Tenant.id == PatientClinicMembership.tenant_id
                ).filter(
                    PatientClinicMembership.patient_id == p.id,
                    PatientClinicMembership.status == "active",
                    Tenant.status == "active",
                ).order_by(PatientClinicMembership.is_primary.desc(), PatientClinicMembership.created_at.asc()).first()
                p.user.active_tenant_id = fallback.tenant_id if fallback else None
            p.user.token_version = (p.user.token_version or 0) + 1
            db.query(RefreshToken).filter(
                RefreshToken.user_id == p.user.id, RefreshToken.revoked.is_(False)
            ).update({"revoked": True}, synchronize_session=False)
    log_phi(db, user_id=me.id, patient_id=p.id, action="delete",
            resource="patient", resource_id=p.id, tenant_id=me.tenant_id, request=request)
