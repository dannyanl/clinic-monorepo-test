from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, MedicalRecord, Patient, Prescription, User
from app.schemas import MedicalRecordCreate, MedicalRecordOut, MedicalRecordUpdate

router = APIRouter()


def _doctor_for_user(user: User, db: Session, doctor_id: int | None = None) -> Doctor:
    """
    Resolve the Doctor that should author a medical record.
    - Doctor users: must use their own profile
    - Admin users: must pass a doctor_id from their own clinic
    """
    if user.role == "doctor":
        d = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not d:
            raise HTTPException(403, "Doctor profile required")
        assert_own_tenant(user, d.tenant_id, db)
        return d
    # Admin or receptionist must specify a doctor from their clinic
    if not doctor_id:
        raise HTTPException(400, "doctor_id is required for non-doctor users")
    d = db.get(Doctor, doctor_id)
    if not d:
        raise HTTPException(404, "Doctor not found")
    # Admins may operate within their active clinic network; all other roles
    # remain limited to their own clinic. Missing tenant ownership is denied.
    assert_own_tenant(user, d.tenant_id, db)
    return d


def _assert_patient_access(patient_id: int, user: User, db: Session) -> Patient:
    """Return Patient if user is allowed to access their records, else raise 403."""
    p = db.get(Patient, patient_id)
    if (not p or p.deleted_at is not None or not p.user
            or p.user.deleted_at is not None
            or p.user.tenant_id != p.tenant_id):
        raise HTTPException(404, "Patient not found")
    if user.role == "patient":
        if p.user_id != user.id or p.tenant_id != user.tenant_id:
            raise HTTPException(403, "Forbidden")
    else:
        # Staff access follows the centralized clinic/network scope.
        assert_own_tenant(user, p.tenant_id, db)
    return p


@router.get("/patient/{patient_id}", response_model=list[MedicalRecordOut],
           dependencies=[Depends(require_permission("medical_records", "read",
                           "doctor", "admin", "receptionist", "patient"))])
def list_for_patient(patient_id: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    patient = _assert_patient_access(patient_id, user, db)
    query = db.query(MedicalRecord).join(Doctor, MedicalRecord.doctor_id == Doctor.id).filter(
        MedicalRecord.patient_id == patient_id,
        Doctor.tenant_id == patient.tenant_id,
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(MedicalRecord.doctor_id == doctor.id)
    rows = query.order_by(MedicalRecord.created_at.desc()).all()
    log_phi(
        db, user_id=user.id, patient_id=patient_id, action="view",
        resource="medical_record_list", tenant_id=patient.tenant_id, request=request,
    )
    return rows


@router.post("", response_model=MedicalRecordOut, status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write",
                             "doctor", "admin"))])
def create_record(payload: MedicalRecordCreate, request: Request,
                  user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    patient = _assert_patient_access(payload.patient_id, user, db)
    if (payload.systolic_bp_mm_hg is None) != (payload.diastolic_bp_mm_hg is None):
        raise HTTPException(422, "Systolic and diastolic blood pressure must be recorded together")
    doctor = _doctor_for_user(user, db, getattr(payload, "doctor_id", None))
    if patient.tenant_id != doctor.tenant_id:
        raise HTTPException(409, "Patient and authoring doctor must belong to the same clinic")
    if payload.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == payload.appointment_id,
            Appointment.tenant_id == patient.tenant_id,
            Appointment.deleted_at.is_(None),
        ).with_for_update().first()
        if not appointment:
            raise HTTPException(404, "Appointment not found")
        if appointment.patient_id != patient.id or appointment.doctor_id != doctor.id:
            raise HTTPException(409, "Appointment does not match the medical record patient and doctor")
        if appointment.status in {
            AppointmentStatus.CANCELLED.value, AppointmentStatus.NO_SHOW.value,
        }:
            raise HTTPException(409, "Cannot create a medical record for a cancelled or missed appointment")
        if db.query(MedicalRecord.id).filter(
            MedicalRecord.appointment_id == appointment.id
        ).first():
            raise HTTPException(409, "A medical record already exists for this appointment")
    rec = MedicalRecord(
        patient_id=payload.patient_id, doctor_id=doctor.id,
        appointment_id=payload.appointment_id,
        chief_complaint=payload.chief_complaint, diagnosis=payload.diagnosis,
        icd10_code=payload.icd10_code, icd11_code=payload.icd11_code,
        treatment_plan=payload.treatment_plan, notes=payload.notes,
        systolic_bp_mm_hg=payload.systolic_bp_mm_hg,
        diastolic_bp_mm_hg=payload.diastolic_bp_mm_hg,
        heart_rate_bpm=payload.heart_rate_bpm,
        respiratory_rate_min=payload.respiratory_rate_min,
        temperature_celsius=payload.temperature_celsius,
        oxygen_saturation_pct=payload.oxygen_saturation_pct,
        weight_kg=payload.weight_kg, height_cm=payload.height_cm,
    )
    db.add(rec); db.flush()
    for pr in payload.prescriptions:
        db.add(Prescription(record_id=rec.id, **pr.model_dump()))
    # log_phi commits the record, prescriptions and audit event atomically.
    log_phi(
        db, user_id=user.id, patient_id=rec.patient_id, action="edit",
        resource="medical_record", resource_id=rec.id, request=request,
        tenant_id=patient.tenant_id,
    )
    db.refresh(rec)
    log_activity(db, user_id=user.id, action="ehr.create", entity="medical_record",
                 entity_id=rec.id, request=request)
    return rec


@router.patch("/{record_id}", response_model=MedicalRecordOut,
              dependencies=[Depends(require_permission("medical_records", "write",
                              "doctor", "admin"))])
def update_record(record_id: int, payload: MedicalRecordUpdate, request: Request,
                  user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    rec = db.get(MedicalRecord, record_id)
    if not rec:
        raise HTTPException(404, "Not found")
    # Validate the patient and authoring doctor before allowing edits.
    patient = _assert_patient_access(rec.patient_id, user, db)
    if not rec.doctor or rec.doctor.tenant_id != patient.tenant_id:
        raise HTTPException(404, "Medical record not found")
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not doctor or doctor.id != rec.doctor_id:
            raise HTTPException(403, "Doctors may only edit their own medical records")
    data = payload.model_dump(exclude_unset=True)
    prescriptions = data.pop("prescriptions", None)
    merged_systolic = data.get("systolic_bp_mm_hg", rec.systolic_bp_mm_hg)
    merged_diastolic = data.get("diastolic_bp_mm_hg", rec.diastolic_bp_mm_hg)
    if (merged_systolic is None) != (merged_diastolic is None):
        raise HTTPException(422, "Systolic and diastolic blood pressure must be recorded together")
    if merged_systolic is not None and merged_systolic <= merged_diastolic:
        raise HTTPException(422, "Systolic blood pressure must be greater than diastolic pressure")
    for k, v in data.items():
        setattr(rec, k, v)
    if prescriptions is not None:
        db.query(Prescription).filter(Prescription.record_id == rec.id).delete()
        for pr in prescriptions:
            db.add(Prescription(record_id=rec.id, **pr))
    # Commit the update and its PHI audit event in the same transaction.
    log_phi(
        db, user_id=user.id, patient_id=rec.patient_id, action="edit",
        resource="medical_record", resource_id=rec.id, request=request,
        tenant_id=patient.tenant_id,
    )
    db.refresh(rec)
    log_activity(db, user_id=user.id, action="ehr.update", entity="medical_record",
                 entity_id=rec.id, request=request)
    return rec


@router.get("/{record_id}", response_model=MedicalRecordOut,
           dependencies=[Depends(require_permission("medical_records", "read",
                           "doctor", "admin", "receptionist", "patient"))])
def get_record(record_id: int, request: Request, db: Session = Depends(get_db),
               user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    rec = db.get(MedicalRecord, record_id)
    if not rec:
        raise HTTPException(404, "Not found")
    patient = _assert_patient_access(rec.patient_id, user, db)
    if not rec.doctor or rec.doctor.tenant_id != patient.tenant_id:
        raise HTTPException(404, "Medical record not found")
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not doctor or doctor.id != rec.doctor_id:
            raise HTTPException(404, "Medical record not found")
    log_phi(
        db, user_id=user.id, patient_id=rec.patient_id, action="view",
        resource="medical_record", resource_id=rec.id,
        tenant_id=patient.tenant_id, request=request,
    )
    return rec
