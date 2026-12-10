from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import Doctor, MedicalRecord, Patient, Prescription, User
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
        return d
    # Admin or receptionist must specify a doctor from their clinic
    if not doctor_id:
        raise HTTPException(400, "doctor_id is required for non-doctor users")
    d = db.get(Doctor, doctor_id)
    if not d:
        raise HTTPException(404, "Doctor not found")
    # Ensure the doctor belongs to the same clinic
    if d.tenant_id and user.tenant_id and d.tenant_id != user.tenant_id:
        raise HTTPException(403, "Doctor belongs to a different clinic")
    return d


def _assert_patient_access(patient_id: int, user: User, db: Session) -> Patient:
    """Return Patient if user is allowed to access their records, else raise 403."""
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(404, "Patient not found")
    if user.role == "patient":
        if p.user_id != user.id:
            raise HTTPException(403, "Forbidden")
    else:
        # Staff: must be same tenant
        if p.tenant_id and user.tenant_id and p.tenant_id != user.tenant_id:
            raise HTTPException(403, "Patient belongs to a different clinic")
    return p


@router.get("/patient/{patient_id}", response_model=list[MedicalRecordOut])
def list_for_patient(patient_id: int, db: Session = Depends(get_db),
                     user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    _assert_patient_access(patient_id, user, db)
    rows = (
        db.query(MedicalRecord)
        .filter(MedicalRecord.patient_id == patient_id)
        .order_by(MedicalRecord.created_at.desc())
        .all()
    )
    try:
        log_phi(db, user_id=user.id, patient_id=patient_id, action="view",
                resource="medical_record_list",
                tenant_id=getattr(user, "tenant_id", None))
    except Exception:
        pass
    return rows


@router.post("", response_model=MedicalRecordOut, status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write",
                             "doctor", "admin"))])
def create_record(payload: MedicalRecordCreate, request: Request,
                  user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    _assert_patient_access(payload.patient_id, user, db)
    doctor = _doctor_for_user(user, db, getattr(payload, "doctor_id", None))
    rec = MedicalRecord(
        patient_id=payload.patient_id, doctor_id=doctor.id,
        appointment_id=payload.appointment_id,
        chief_complaint=payload.chief_complaint, diagnosis=payload.diagnosis,
        treatment_plan=payload.treatment_plan, notes=payload.notes,
    )
    db.add(rec); db.flush()
    for pr in payload.prescriptions:
        db.add(Prescription(record_id=rec.id, **pr.model_dump()))
    db.commit(); db.refresh(rec)
    try:
        log_phi(db, user_id=user.id, patient_id=rec.patient_id, action="edit",
                resource="medical_record", resource_id=rec.id, request=request,
                tenant_id=getattr(user, "tenant_id", None))
    except Exception:
        pass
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
    # Validate the patient is in same clinic
    _assert_patient_access(rec.patient_id, user, db)
    data = payload.model_dump(exclude_unset=True)
    prescriptions = data.pop("prescriptions", None)
    for k, v in data.items():
        setattr(rec, k, v)
    if prescriptions is not None:
        db.query(Prescription).filter(Prescription.record_id == rec.id).delete()
        for pr in prescriptions:
            db.add(Prescription(record_id=rec.id, **pr))
    db.commit(); db.refresh(rec)
    try:
        log_phi(db, user_id=user.id, patient_id=rec.patient_id, action="edit",
                resource="medical_record", resource_id=rec.id, request=request,
                tenant_id=getattr(user, "tenant_id", None))
    except Exception:
        pass
    log_activity(db, user_id=user.id, action="ehr.update", entity="medical_record",
                 entity_id=rec.id, request=request)
    return rec


@router.get("/{record_id}", response_model=MedicalRecordOut)
def get_record(record_id: int, db: Session = Depends(get_db),
               user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    rec = db.get(MedicalRecord, record_id)
    if not rec:
        raise HTTPException(404, "Not found")
    _assert_patient_access(rec.patient_id, user, db)
    try:
        log_phi(db, user_id=user.id, patient_id=rec.patient_id, action="view",
                resource="medical_record", resource_id=rec.id,
                tenant_id=getattr(user, "tenant_id", None))
    except Exception:
        pass
    return rec
