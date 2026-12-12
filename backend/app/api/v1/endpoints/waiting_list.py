from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, User, WaitingListEntry
from app.schemas import WaitingListCreate, WaitingListOut

router = APIRouter()


@router.post("", response_model=WaitingListOut, status_code=201,
            dependencies=[Depends(require_permission("appointments", "write", "patient"))])
def join(payload: WaitingListCreate, request: Request, user: User = Depends(get_current_active_user),
         db: Session = Depends(get_db)):
    p = db.query(Patient).filter(
        Patient.user_id == user.id,
        Patient.tenant_id == user.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not p:
        raise HTTPException(403, "Patient required")
    entry = WaitingListEntry(patient_id=p.id, tenant_id=p.tenant_id,
                             **payload.model_dump())
    db.add(entry)
    db.flush()
    log_phi(db, user_id=user.id, patient_id=p.id, action="create",
            resource="waiting_list_entry", resource_id=entry.id,
            tenant_id=p.tenant_id, request=request)
    db.refresh(entry)
    return entry


@router.get("", response_model=list[WaitingListOut],
            dependencies=[Depends(require_permission("appointments", "read",
                            Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR))])
def list_all(request: Request, user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    query = (
        db.query(WaitingListEntry)
        .join(Patient, WaitingListEntry.patient_id == Patient.id)
        .filter(
            WaitingListEntry.status == "open",
            WaitingListEntry.tenant_id.in_(ids),
            Patient.tenant_id == WaitingListEntry.tenant_id,
            Patient.deleted_at.is_(None),
            Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
        )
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
        query = query.filter(
            WaitingListEntry.patient_id.in_(record_patients.union(appointment_patients))
        )
    rows = query.all()
    log_phi_batch(
        db, user_id=user.id, action="read", resource="waiting_list_entry",
        request=request,
        accesses=[
            {"patient_id": row.patient_id, "tenant_id": row.tenant_id, "resource_id": row.id}
            for row in rows
        ],
    )
    return rows


@router.delete("/{entry_id}", status_code=204,
            dependencies=[Depends(require_permission("appointments", "write",
                            Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.PATIENT))])
def remove(entry_id: int, request: Request, user: User = Depends(get_current_active_user),
           db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    entry = db.get(WaitingListEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Not found")
    if user.role == "patient":
        own = db.query(Patient).filter(
            Patient.user_id == user.id, Patient.id == entry.patient_id,
            Patient.tenant_id == user.tenant_id, Patient.deleted_at.is_(None),
        ).first()
        if not own:
            raise HTTPException(403, "Forbidden")
    elif entry.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    elif user.role == Role.DOCTOR:
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
        ).first()
        if not doctor:
            raise HTTPException(404, "Not found")
        assigned = db.query(MedicalRecord.id).filter(
            MedicalRecord.patient_id == entry.patient_id,
            MedicalRecord.doctor_id == doctor.id,
        ).first() or db.query(Appointment.id).filter(
            Appointment.patient_id == entry.patient_id,
            Appointment.doctor_id == doctor.id,
            Appointment.deleted_at.is_(None),
        ).first()
        if not assigned:
            raise HTTPException(404, "Not found")
    patient = db.query(Patient).filter(
        Patient.id == entry.patient_id, Patient.tenant_id == entry.tenant_id,
    ).first()
    if patient:
        log_phi(db, user_id=user.id, patient_id=patient.id, action="delete",
                resource="waiting_list_entry", resource_id=entry.id,
                tenant_id=entry.tenant_id, request=request)
    db.delete(entry)
    db.commit()
