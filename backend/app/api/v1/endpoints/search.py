from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.rate_limit import limiter
from app.core.phi_audit import log_phi_batch
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, User

router = APIRouter()


@router.get("",
           dependencies=[Depends(require_permission("patients", "read",
                           Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST))])
@limiter.limit("30/minute")
def search(request: Request, q: str = Query(..., min_length=2),
           user: User = Depends(get_current_active_user),
           db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    like = f"%{q}%"
    patient_query = (
        db.query(Patient).join(User, User.id == Patient.user_id)
        .filter(
            Patient.deleted_at.is_(None),
            Patient.tenant_id.in_(ids),
            User.tenant_id == Patient.tenant_id,
            User.deleted_at.is_(None),
        )
        .filter(or_(
            User.full_name.ilike(like),
            User.email.ilike(like),
            Patient.dni.ilike(like),
        ))
    )
    if user.role == Role.DOCTOR:
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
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
        patient_query = patient_query.filter(
            or_(Patient.id.in_(record_patients), Patient.id.in_(appointment_patients))
        )
    patients = patient_query.limit(20).all()
    doctors = (
        db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.specialty))
        .join(User, User.id == Doctor.user_id)
        .filter(Doctor.tenant_id.in_(ids), User.tenant_id == Doctor.tenant_id, User.is_active.is_(True))
        .filter(or_(User.full_name.ilike(like), Doctor.license_number.ilike(like)))
        .limit(20).all()
    )
    log_phi_batch(
        db, user_id=user.id, action="read", resource="patient_search",
        request=request,
        accesses=[
            {"patient_id": patient.id, "tenant_id": patient.tenant_id, "resource_id": patient.id}
            for patient in patients
        ],
    )
    return {
        "patients": [
            {"id": p.id, "name": p.user.full_name, "email": p.user.email, "dni": p.dni}
            for p in patients
        ],
        "doctors": [
            {"id": d.id, "name": d.user.full_name,
             "specialty": d.specialty.name if d.specialty else None,
             "license": d.license_number}
            for d in doctors
        ],
    }
