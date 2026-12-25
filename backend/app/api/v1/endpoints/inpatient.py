from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, ClinicalEncounter, Doctor, Location, Patient, User
from app.models.inpatient import InpatientAdmission, InpatientBed, InpatientTransfer, InpatientUnit, NursingNote
from app.schemas.inpatient import (
    InpatientUnitCreate, InpatientBedCreate, InpatientBedStatusUpdate,
    InpatientAdmissionCreate, InpatientTransferCreate, NursingNoteCreate, InpatientDischarge,
)

router = APIRouter()
READ_ROLES = ("admin", "doctor", "receptionist", "nurse")
ADMIT_ROLES = ("admin", "doctor", "nurse")
NURSING_ROLES = ("admin", "doctor", "nurse")


def _now(value: datetime | None) -> datetime:
    result = value or datetime.now(timezone.utc)
    if result.tzinfo is None or result.utcoffset() is None:
        raise HTTPException(422, "Date/time must include a timezone")
    return result

def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _unit(unit_id: int, user: User, db: Session, *, lock: bool = False) -> InpatientUnit:
    query = db.query(InpatientUnit).filter(
        InpatientUnit.id == unit_id,
        InpatientUnit.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if lock:
        query = query.with_for_update()
    unit = query.first()
    if not unit:
        raise HTTPException(404, "Inpatient unit not found")
    return unit


def _admission(admission_id: int, user: User, db: Session, *, lock: bool = False) -> InpatientAdmission:
    query = db.query(InpatientAdmission).filter(
        InpatientAdmission.id == admission_id,
        InpatientAdmission.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id,
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(InpatientAdmission.attending_doctor_id == doctor.id)
    if lock:
        query = query.with_for_update()
    row = query.first()
    if not row:
        raise HTTPException(404, "Inpatient admission not found")
    return row


def _bed_occupied(bed_id: int, tenant_id: int, db: Session, exclude_admission_id: int | None = None) -> bool:
    query = db.query(InpatientAdmission.id).filter(
        InpatientAdmission.tenant_id == tenant_id,
        InpatientAdmission.current_bed_id == bed_id,
        InpatientAdmission.status == "admitted",
    )
    if exclude_admission_id:
        query = query.filter(InpatientAdmission.id != exclude_admission_id)
    return query.first() is not None


def _serialize_admission(row: InpatientAdmission, db: Session) -> dict:
    bed = db.query(InpatientBed).filter(
        InpatientBed.id == row.current_bed_id, InpatientBed.tenant_id == row.tenant_id,
    ).first()
    unit = db.query(InpatientUnit).filter(
        InpatientUnit.id == bed.unit_id, InpatientUnit.tenant_id == row.tenant_id,
    ).first() if bed else None
    transfers = db.query(InpatientTransfer).filter(
        InpatientTransfer.admission_id == row.id, InpatientTransfer.tenant_id == row.tenant_id,
    ).order_by(InpatientTransfer.transferred_at.asc(), InpatientTransfer.id.asc()).all()
    notes = db.query(NursingNote).filter(
        NursingNote.admission_id == row.id, NursingNote.tenant_id == row.tenant_id,
    ).order_by(NursingNote.recorded_at.desc(), NursingNote.id.desc()).limit(100).all()
    return {
        "id": row.id, "tenant_id": row.tenant_id, "encounter_id": row.encounter_id,
        "patient_id": row.patient_id, "attending_doctor_id": row.attending_doctor_id,
        "current_bed_id": row.current_bed_id, "unit_id": unit.id if unit else None,
        "unit_name": unit.name if unit else None, "bed_label": bed.bed_label if bed else None,
        "admission_reason": row.admission_reason, "priority": row.priority, "status": row.status,
        "admitted_at": row.admitted_at, "discharge_summary": row.discharge_summary,
        "discharge_condition": row.discharge_condition,
        "discharge_instructions": row.discharge_instructions, "discharged_at": row.discharged_at,
        "discharged_by_id": row.discharged_by_id,
        "transfers": [{
            "id": x.id, "from_bed_id": x.from_bed_id, "to_bed_id": x.to_bed_id,
            "reason": x.reason, "transferred_at": x.transferred_at,
            "transferred_by_id": x.transferred_by_id,
        } for x in transfers],
        "nursing_notes": [{
            "id": x.id, "note_type": x.note_type, "shift": x.shift, "note": x.note,
            "observations": x.observations, "pain_score": x.pain_score,
            "recorded_by_id": x.recorded_by_id, "recorded_at": x.recorded_at,
        } for x in notes],
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


def _audit(db: Session, user: User, row: InpatientAdmission, request: Request, action: str, resource: str = "inpatient_admission") -> None:
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action=action,
            resource=resource, resource_id=row.id, tenant_id=row.tenant_id, request=request)


@router.get("/units", response_model=list[dict],
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def list_units(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    rows = db.query(InpatientUnit).filter(
        InpatientUnit.tenant_id.in_(tenant_scope_ids(user, db)), InpatientUnit.is_active.is_(True),
    ).order_by(InpatientUnit.name).all()
    return [{
        "id": x.id, "name": x.name, "unit_type": x.unit_type,
        "description": x.description, "location_id": x.location_id,
    } for x in rows]


@router.post("/units", status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write", "admin"))])
def create_unit(payload: InpatientUnitCreate, db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    if payload.location_id:
        location = db.query(Location).filter(
            Location.id == payload.location_id, Location.tenant_id == user.tenant_id,
        ).first()
        if not location:
            raise HTTPException(404, "Clinic location not found")
    if not payload.name.strip():
        raise HTTPException(422, "Unit name cannot be blank")
    if db.query(InpatientUnit.id).filter(
        InpatientUnit.tenant_id == user.tenant_id, InpatientUnit.name == payload.name.strip(),
    ).first():
        raise HTTPException(409, "An inpatient unit with this name already exists")
    row = InpatientUnit(
        tenant_id=user.tenant_id, location_id=payload.location_id, name=payload.name.strip(),
        unit_type=payload.unit_type, description=payload.description,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "unit_type": row.unit_type,
            "description": row.description, "location_id": row.location_id}


@router.get("/beds", response_model=list[dict],
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def list_beds(unit_id: int | None = Query(default=None, ge=1),
              db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    query = db.query(InpatientBed, InpatientUnit).join(
        InpatientUnit, InpatientUnit.id == InpatientBed.unit_id,
    ).filter(
        InpatientBed.tenant_id.in_(tenant_scope_ids(user, db)),
        InpatientUnit.tenant_id == InpatientBed.tenant_id,
        InpatientUnit.is_active.is_(True),
    )
    if unit_id:
        query = query.filter(InpatientBed.unit_id == unit_id)
    rows = query.order_by(InpatientUnit.name, InpatientBed.bed_label).all()
    return [{
        "id": bed.id, "unit_id": unit.id, "unit_name": unit.name,
        "bed_label": bed.bed_label, "bed_type": bed.bed_type,
        "status": bed.status,
        "occupied": _bed_occupied(bed.id, bed.tenant_id, db),
        "notes": bed.notes,
    } for bed, unit in rows]


@router.post("/units/{unit_id}/beds", status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write", "admin"))])
def create_bed(unit_id: int, payload: InpatientBedCreate,
               db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    unit = _unit(unit_id, user, db)
    if not unit.is_active:
        raise HTTPException(409, "Cannot add beds to an inactive unit")
    if not payload.bed_label.strip():
        raise HTTPException(422, "Bed label cannot be blank")
    if db.query(InpatientBed.id).filter(
        InpatientBed.tenant_id == unit.tenant_id, InpatientBed.unit_id == unit.id,
        InpatientBed.bed_label == payload.bed_label.strip(),
    ).first():
        raise HTTPException(409, "A bed with this label already exists in the unit")
    row = InpatientBed(
        tenant_id=unit.tenant_id, unit_id=unit.id, bed_label=payload.bed_label.strip(),
        bed_type=payload.bed_type, notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "unit_id": row.unit_id, "bed_label": row.bed_label,
            "bed_type": row.bed_type, "status": row.status, "occupied": False}


@router.patch("/beds/{bed_id}/status",
              dependencies=[Depends(require_permission("medical_records", "write", "admin"))])
def update_bed_status(bed_id: int, payload: InpatientBedStatusUpdate,
                      db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    bed = db.query(InpatientBed).filter(
        InpatientBed.id == bed_id, InpatientBed.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not bed:
        raise HTTPException(404, "Bed not found")
    if payload.status != "available" and _bed_occupied(bed.id, bed.tenant_id, db):
        raise HTTPException(409, "An occupied bed cannot be blocked or placed under maintenance")
    bed.status = payload.status
    db.commit()
    db.refresh(bed)
    return {"id": bed.id, "status": bed.status, "occupied": _bed_occupied(bed.id, bed.tenant_id, db)}


@router.get("/admissions", response_model=list[dict],
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def list_admissions(status: str | None = Query(default=None, pattern="^(admitted|discharged)$"),
                    patient_id: int | None = Query(default=None, ge=1),
                    limit: int = Query(default=50, ge=1, le=100), request: Request = None,
                    db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    query = db.query(InpatientAdmission).filter(
        InpatientAdmission.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if status:
        query = query.filter(InpatientAdmission.status == status)
    if patient_id:
        query = query.filter(InpatientAdmission.patient_id == patient_id)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(InpatientAdmission.attending_doctor_id == doctor.id)
    rows = query.order_by(InpatientAdmission.admitted_at.desc()).limit(limit).all()
    for row in rows:
        _audit(db, user, row, request, "view", "inpatient_admission_list")
    return [_serialize_admission(row, db) for row in rows]


@router.post("/admissions", status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write", *ADMIT_ROLES))])
def create_admission(payload: InpatientAdmissionCreate, request: Request,
                     db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == payload.encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not encounter:
        raise HTTPException(404, "Inpatient clinical encounter not found")
    if encounter.encounter_type not in {"inpatient", "emergency"}:
        raise HTTPException(409, "Admission requires an inpatient or emergency encounter")
    if encounter.status == "completed":
        raise HTTPException(409, "A completed encounter cannot be admitted")
    patient = db.query(Patient).filter(
        Patient.id == encounter.patient_id, Patient.tenant_id == encounter.tenant_id,
        Patient.deleted_at.is_(None),
    ).with_for_update().first()
    if (not patient or not patient.user or patient.user.deleted_at is not None
            or patient.user.tenant_id != patient.tenant_id):
        raise HTTPException(404, "Patient not found")
    assert_own_tenant(user, encounter.tenant_id, db)
    doctor = db.query(Doctor).filter(
        Doctor.id == (payload.attending_doctor_id or encounter.doctor_id),
        Doctor.tenant_id == encounter.tenant_id,
    ).first()
    if not doctor:
        raise HTTPException(404, "Attending doctor not found in this clinic")
    if user.role == "doctor" and doctor.user_id != user.id:
        raise HTTPException(403, "Doctors may only admit under their own care")
    bed = db.query(InpatientBed).filter(
        InpatientBed.id == payload.bed_id, InpatientBed.tenant_id == encounter.tenant_id,
    ).with_for_update().first()
    if not bed:
        raise HTTPException(404, "Bed not found in this clinic")
    unit = db.query(InpatientUnit).filter(
        InpatientUnit.id == bed.unit_id, InpatientUnit.tenant_id == encounter.tenant_id,
        InpatientUnit.is_active.is_(True),
    ).first()
    if not unit:
        raise HTTPException(409, "Bed unit is inactive or invalid")
    if bed.status != "available":
        raise HTTPException(409, "Bed is not available for admission")
    if encounter.location_id is not None and unit.location_id is not None and encounter.location_id != unit.location_id:
        raise HTTPException(409, "Bed unit and inpatient encounter must belong to the same clinic location")
    if _bed_occupied(bed.id, encounter.tenant_id, db):
        raise HTTPException(409, "Bed is already occupied")
    existing = db.query(InpatientAdmission).filter(
        InpatientAdmission.tenant_id == encounter.tenant_id,
        InpatientAdmission.patient_id == patient.id,
        InpatientAdmission.status == "admitted",
    ).with_for_update().first()
    if existing:
        raise HTTPException(409, "Patient already has an active inpatient admission")
    duplicate = db.query(InpatientAdmission.id).filter(
        InpatientAdmission.encounter_id == encounter.id,
    ).first()
    if duplicate:
        raise HTTPException(409, "Encounter already has an inpatient admission")
    now = _now(payload.admitted_at)
    if now > datetime.now(timezone.utc):
        raise HTTPException(422, "Admission time cannot be in the future")
    if not payload.admission_reason.strip():
        raise HTTPException(422, "Admission reason cannot be blank")
    row = InpatientAdmission(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, patient_id=patient.id,
        attending_doctor_id=doctor.id, current_bed_id=bed.id,
        admission_reason=payload.admission_reason.strip(), priority=payload.priority,
        status="admitted", admitted_at=now, created_by_id=user.id,
    )
    db.add(row)
    encounter.status = "in_progress"
    encounter.started_at = encounter.started_at or now
    db.flush()
    _audit(db, user, row, request, "create")
    db.commit()
    db.refresh(row)
    return _serialize_admission(row, db)


@router.get("/admissions/{admission_id}", response_model=dict,
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def get_admission(admission_id: int, request: Request,
                  db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _admission(admission_id, user, db)
    _audit(db, user, row, request, "view")
    return _serialize_admission(row, db)


@router.post("/admissions/{admission_id}/transfers", status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write", *NURSING_ROLES))])
def transfer_admission(admission_id: int, payload: InpatientTransferCreate, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _admission(admission_id, user, db, lock=True)
    if row.status != "admitted":
        raise HTTPException(409, "Discharged admissions cannot be transferred")
    target = db.query(InpatientBed).filter(
        InpatientBed.id == payload.to_bed_id, InpatientBed.tenant_id == row.tenant_id,
    ).with_for_update().first()
    if not target:
        raise HTTPException(404, "Destination bed not found in this clinic")
    if target.id == row.current_bed_id:
        raise HTTPException(409, "Destination bed is already assigned to this patient")
    unit = db.query(InpatientUnit).filter(
        InpatientUnit.id == target.unit_id, InpatientUnit.tenant_id == row.tenant_id,
        InpatientUnit.is_active.is_(True),
    ).first()
    if not unit or target.status != "available" or _bed_occupied(target.id, row.tenant_id, db):
        raise HTTPException(409, "Destination bed is not available")
    now = _now(payload.transferred_at)
    if _utc(now) < _utc(row.admitted_at):
        raise HTTPException(422, "Transfer time cannot precede admission time")
    if now > datetime.now(timezone.utc):
        raise HTTPException(422, "Transfer time cannot be in the future")
    old_bed_id = row.current_bed_id
    if not payload.reason.strip():
        raise HTTPException(422, "Transfer reason cannot be blank")
    transfer = InpatientTransfer(
        tenant_id=row.tenant_id, admission_id=row.id, from_bed_id=old_bed_id,
        to_bed_id=target.id, reason=payload.reason.strip(), transferred_at=now,
        transferred_by_id=user.id,
    )
    db.add(transfer)
    row.current_bed_id = target.id
    db.flush()
    _audit(db, user, row, request, "transfer")
    db.commit()
    db.refresh(transfer)
    db.refresh(row)
    return {"id": transfer.id, "admission_id": row.id, "from_bed_id": old_bed_id,
            "to_bed_id": target.id, "reason": transfer.reason, "transferred_at": now}


@router.post("/admissions/{admission_id}/nursing-notes", status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write", *NURSING_ROLES))])
def add_nursing_note(admission_id: int, payload: NursingNoteCreate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _admission(admission_id, user, db, lock=True)
    if row.status != "admitted":
        raise HTTPException(409, "Nursing notes cannot be added after discharge")
    if not payload.note.strip():
        raise HTTPException(422, "Nursing note cannot be blank")
    recorded_at = _now(payload.recorded_at)
    if _utc(recorded_at) < _utc(row.admitted_at) or _utc(recorded_at) > datetime.now(timezone.utc):
        raise HTTPException(422, "Nursing note time must fall within the inpatient stay")
    note = NursingNote(
        tenant_id=row.tenant_id, admission_id=row.id, note_type=payload.note_type,
        shift=payload.shift, note=payload.note.strip(), observations=payload.observations,
        pain_score=payload.pain_score, recorded_by_id=user.id, recorded_at=recorded_at,
    )
    db.add(note)
    db.flush()
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action="create",
            resource="nursing_note", resource_id=note.id, tenant_id=row.tenant_id, request=request)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "admission_id": row.id, "note_type": note.note_type,
            "shift": note.shift, "note": note.note, "observations": note.observations,
            "pain_score": note.pain_score, "recorded_by_id": note.recorded_by_id,
            "recorded_at": note.recorded_at}


@router.post("/admissions/{admission_id}/discharge", response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", "admin", "doctor"))])
def discharge_admission(admission_id: int, payload: InpatientDischarge, request: Request,
                        db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _admission(admission_id, user, db, lock=True)
    if row.status != "admitted":
        raise HTTPException(409, "Admission has already been discharged")
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == row.encounter_id, ClinicalEncounter.tenant_id == row.tenant_id,
    ).with_for_update().first()
    if not encounter or encounter.status == "completed":
        raise HTTPException(409, "Linked inpatient encounter is not open")
    now = _now(payload.discharged_at)
    if not payload.discharge_summary.strip() or not payload.discharge_condition.strip() or not payload.discharge_instructions.strip():
        raise HTTPException(422, "Discharge summary, condition and instructions are required")
    if _utc(now) < _utc(row.admitted_at):
        raise HTTPException(422, "Discharge time cannot precede admission time")
    if now > datetime.now(timezone.utc):
        raise HTTPException(422, "Discharge time cannot be in the future")
    row.discharge_summary = payload.discharge_summary.strip()
    row.discharge_condition = payload.discharge_condition.strip()
    row.discharge_instructions = payload.discharge_instructions.strip()
    row.discharged_at = now
    row.discharged_by_id = user.id
    row.status = "discharged"
    encounter.status = "completed"
    encounter.ended_at = now
    encounter.closed_at = now
    encounter.closed_by_id = user.id
    appointment = None
    if encounter.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == encounter.appointment_id,
            Appointment.tenant_id == row.tenant_id,
        ).with_for_update().first()
        if (not appointment or appointment.patient_id != row.patient_id
                or appointment.doctor_id != encounter.doctor_id
                or appointment.status != AppointmentStatus.CHECKED_IN.value):
            raise HTTPException(409, "Linked appointment is no longer valid for inpatient discharge")
        appointment.status = AppointmentStatus.COMPLETED.value
    db.flush()
    _audit(db, user, row, request, "discharge")
    log_phi(
        db, user_id=user.id, patient_id=row.patient_id, action="close",
        resource="clinical_inpatient_encounter", resource_id=encounter.id,
        tenant_id=row.tenant_id, request=request,
    )
    if appointment is not None:
        log_phi(
            db, user_id=user.id, patient_id=row.patient_id, action="update",
            resource="appointment", resource_id=appointment.id,
            tenant_id=row.tenant_id, request=request,
        )
    db.commit()
    db.refresh(row)
    return _serialize_admission(row, db)
