from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, ClinicalEncounter, Doctor, Patient, User
from app.models.surgical import SurgicalCase, SurgicalEvent, SurgicalMaterial, SurgicalRecovery
from app.schemas.surgical import (
    SurgicalCaseCreate, SurgicalPreopUpdate, SurgicalConsentConfirmation, SurgicalStart,
    SurgicalEventCreate, SurgicalMaterialCreate, SurgicalIntraopUpdate, SurgicalRecoveryCreate,
)

router = APIRouter()
READ_ROLES = ("admin", "doctor", "receptionist", "nurse")
WRITE_ROLES = ("admin", "doctor", "nurse")


def _case(case_id: int, user: User, db: Session, *, lock: bool = False) -> SurgicalCase:
    query = db.query(SurgicalCase).filter(
        SurgicalCase.id == case_id,
        SurgicalCase.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(SurgicalCase.surgeon_id == doctor.id)
    if lock:
        query = query.with_for_update()
    case = query.first()
    if not case:
        raise HTTPException(404, "Surgical case not found")
    return case


def _serialize(case: SurgicalCase, db: Session) -> dict:
    events = db.query(SurgicalEvent).filter(
        SurgicalEvent.surgical_case_id == case.id, SurgicalEvent.tenant_id == case.tenant_id,
    ).order_by(SurgicalEvent.occurred_at.asc(), SurgicalEvent.id.asc()).all()
    materials = db.query(SurgicalMaterial).filter(
        SurgicalMaterial.surgical_case_id == case.id, SurgicalMaterial.tenant_id == case.tenant_id,
    ).order_by(SurgicalMaterial.created_at.asc()).all()
    recovery = db.query(SurgicalRecovery).filter(
        SurgicalRecovery.surgical_case_id == case.id, SurgicalRecovery.tenant_id == case.tenant_id,
    ).first()
    return {
        "id": case.id, "tenant_id": case.tenant_id, "encounter_id": case.encounter_id,
        "appointment_id": case.appointment_id, "patient_id": case.patient_id,
        "surgeon_id": case.surgeon_id, "anesthetist_id": case.anesthetist_id,
        "location_id": case.location_id, "operating_room": case.operating_room,
        "procedure_name": case.procedure_name, "procedure_code": case.procedure_code,
        "diagnosis": case.diagnosis, "urgency": case.urgency, "status": case.status,
        "scheduled_at": case.scheduled_at, "estimated_duration_minutes": case.estimated_duration_minutes,
        "preoperative_assessment": case.preoperative_assessment, "asa_class": case.asa_class,
        "fasting_confirmed": case.fasting_confirmed, "allergies_reviewed": case.allergies_reviewed,
        "identity_site_verified": case.identity_site_verified,
        "consent_confirmed_at": case.consent_confirmed_at,
        "anesthesia_type": case.anesthesia_type, "anesthesia_notes": case.anesthesia_notes,
        "planned_start_at": case.planned_start_at, "incision_at": case.incision_at,
        "closure_at": case.closure_at, "ended_at": case.ended_at,
        "operative_findings": case.operative_findings, "operative_report": case.operative_report,
        "complications": case.complications,
        "events": [{"id": x.id, "event_type": x.event_type, "description": x.description,
                    "occurred_at": x.occurred_at, "recorded_by_id": x.recorded_by_id} for x in events],
        "materials": [{"id": x.id, "item_name": x.item_name, "quantity": float(x.quantity),
                       "unit": x.unit, "lot_number": x.lot_number, "serial_number": x.serial_number,
                       "notes": x.notes} for x in materials],
        "recovery": None if not recovery else {
            "consciousness": recovery.consciousness, "airway_status": recovery.airway_status,
            "pain_score": recovery.pain_score, "nausea_present": recovery.nausea_present,
            "vital_signs_summary": recovery.vital_signs_summary, "recovery_notes": recovery.recovery_notes,
            "discharge_ready": recovery.discharge_ready, "recorded_at": recovery.recorded_at,
        },
        "created_at": case.created_at, "updated_at": case.updated_at,
    }


def _audit(db: Session, user: User, case: SurgicalCase, request: Request, action: str) -> None:
    log_phi(db, user_id=user.id, patient_id=case.patient_id, action=action,
            resource="surgical_case", resource_id=case.id, tenant_id=case.tenant_id, request=request)


@router.get("", response_model=list[dict],
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def list_surgical_cases(
    status: str | None = Query(default=None, max_length=24),
    patient_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    request: Request = None, db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    query = db.query(SurgicalCase).filter(SurgicalCase.tenant_id.in_(tenant_scope_ids(user, db)))
    if status:
        query = query.filter(SurgicalCase.status == status)
    if patient_id:
        query = query.filter(SurgicalCase.patient_id == patient_id)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(SurgicalCase.surgeon_id == doctor.id)
    cases = query.order_by(SurgicalCase.scheduled_at.desc()).limit(limit).all()
    for case in cases:
        _audit(db, user, case, request, "view")
    return [_serialize(case, db) for case in cases]


@router.post("", status_code=201, response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def create_surgical_case(
    payload: SurgicalCaseCreate, request: Request, db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == payload.encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
        ClinicalEncounter.encounter_type == "surgery",
        ClinicalEncounter.status.in_(("draft", "in_progress")),
    ).first()
    if not encounter:
        raise HTTPException(404, "Open surgical clinical encounter not found")
    if user.role == "doctor":
        surgeon = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == encounter.tenant_id).first()
        if not surgeon or surgeon.id != encounter.doctor_id:
            raise HTTPException(403, "Surgeons may only schedule their own assigned surgical encounters")
    else:
        surgeon_id = payload.surgeon_id or encounter.doctor_id
        surgeon = db.query(Doctor).filter(Doctor.id == surgeon_id, Doctor.tenant_id == encounter.tenant_id).first()
        if not surgeon:
            raise HTTPException(404, "Surgeon not found in this clinic")
    anesthetist = None
    if payload.anesthetist_id:
        anesthetist = db.query(Doctor).filter(
            Doctor.id == payload.anesthetist_id, Doctor.tenant_id == encounter.tenant_id,
        ).first()
        if not anesthetist:
            raise HTTPException(404, "Anesthetist not found in this clinic")
    appointment = None
    if encounter.appointment_id:
        appointment = db.query(Appointment).filter(
            Appointment.id == encounter.appointment_id, Appointment.tenant_id == encounter.tenant_id,
        ).first()
        if not appointment or appointment.patient_id != encounter.patient_id:
            raise HTTPException(409, "Surgical appointment does not match the encounter")
        if appointment.status != AppointmentStatus.CHECKED_IN.value:
            raise HTTPException(409, "Patient must be checked in before surgical admission")
    if payload.scheduled_at.tzinfo is None or payload.scheduled_at.utcoffset() is None:
        raise HTTPException(422, "Surgery schedule must include a timezone")
    proposed_start = payload.scheduled_at
    proposed_end = proposed_start + timedelta(minutes=payload.estimated_duration_minutes)
    active_statuses = ("planned", "preop_ready", "in_progress", "recovery")
    room_cases = db.query(SurgicalCase).filter(
        SurgicalCase.tenant_id == encounter.tenant_id,
        SurgicalCase.operating_room == payload.operating_room,
        SurgicalCase.status.in_(active_statuses),
    ).all()
    surgeon_cases = db.query(SurgicalCase).filter(
        SurgicalCase.tenant_id == encounter.tenant_id,
        SurgicalCase.surgeon_id == surgeon.id,
        SurgicalCase.status.in_(active_statuses),
    ).all()
    for existing in room_cases + surgeon_cases:
        existing_start = existing.scheduled_at
        if existing_start.tzinfo is None:
            existing_start = existing_start.replace(tzinfo=timezone.utc)
        existing_end = existing_start + timedelta(minutes=existing.estimated_duration_minutes)
        if existing_start < proposed_end and existing_end > proposed_start:
            raise HTTPException(409, "Operating room or surgeon already has an overlapping surgical booking")
    if payload.location_id:
        from app.models import Location
        if not db.query(Location.id).filter(
            Location.id == payload.location_id, Location.tenant_id == encounter.tenant_id,
        ).first():
            raise HTTPException(404, "Operating location not found in this clinic")
    case = SurgicalCase(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, appointment_id=encounter.appointment_id,
        patient_id=encounter.patient_id, surgeon_id=surgeon.id,
        anesthetist_id=anesthetist.id if anesthetist else None,
        location_id=payload.location_id or encounter.location_id,
        operating_room=payload.operating_room, procedure_name=payload.procedure_name,
        procedure_code=payload.procedure_code, diagnosis=payload.diagnosis,
        urgency=payload.urgency, scheduled_at=payload.scheduled_at,
        estimated_duration_minutes=payload.estimated_duration_minutes, created_by_id=user.id,
    )
    db.add(case)
    db.flush()
    _audit(db, user, case, request, "create")
    db.refresh(case)
    return _serialize(case, db)


@router.get("/{case_id}", response_model=dict,
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def get_surgical_case(case_id: int, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db)
    _audit(db, user, case, request, "view")
    return _serialize(case, db)


@router.patch("/{case_id}/preoperative", response_model=dict,
              dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def update_preoperative(case_id: int, payload: SurgicalPreopUpdate, request: Request,
                        db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status not in {"planned", "preop_ready"}:
        raise HTTPException(409, "Preoperative assessment is locked after surgery starts")
    for key, value in payload.model_dump().items():
        setattr(case, key, value)
    if case.fasting_confirmed and case.allergies_reviewed and case.identity_site_verified and case.consent_confirmed_at:
        case.status = "preop_ready"
    _audit(db, user, case, request, "update")
    db.refresh(case)
    return _serialize(case, db)


@router.post("/{case_id}/consent", response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def confirm_surgical_consent(case_id: int, payload: SurgicalConsentConfirmation, request: Request,
                             db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    if not payload.confirmed:
        raise HTTPException(422, "Consent confirmation must be explicit")
    case = _case(case_id, user, db, lock=True)
    if case.status not in {"planned", "preop_ready"}:
        raise HTTPException(409, "Consent cannot be confirmed after surgery starts")
    case.consent_confirmed_at = datetime.now(timezone.utc)
    case.consent_confirmed_by_id = user.id
    if case.fasting_confirmed and case.allergies_reviewed and case.identity_site_verified and case.preoperative_assessment and case.asa_class:
        case.status = "preop_ready"
    _audit(db, user, case, request, "consent_confirm")
    db.refresh(case)
    return _serialize(case, db)


@router.post("/{case_id}/start", response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def start_surgery(case_id: int, payload: SurgicalStart, request: Request,
                  db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status != "preop_ready":
        raise HTTPException(409, "Preoperative checklist and consent must be complete")
    case.anesthesia_type = payload.anesthesia_type
    case.anesthesia_notes = payload.anesthesia_notes
    case.planned_start_at = payload.planned_start_at or datetime.now(timezone.utc)
    case.status = "in_progress"
    db.add(SurgicalEvent(tenant_id=case.tenant_id, surgical_case_id=case.id, event_type="surgery_started",
                         description="Surgical procedure started", occurred_at=case.planned_start_at,
                         recorded_by_id=user.id))
    _audit(db, user, case, request, "start")
    db.refresh(case)
    return _serialize(case, db)


@router.post("/{case_id}/events", status_code=201, response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def add_surgical_event(case_id: int, payload: SurgicalEventCreate, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status not in {"in_progress", "recovery"}:
        raise HTTPException(409, "Events can only be recorded during surgery or recovery")
    db.add(SurgicalEvent(tenant_id=case.tenant_id, surgical_case_id=case.id,
                         event_type=payload.event_type, description=payload.description,
                         occurred_at=payload.occurred_at, recorded_by_id=user.id))
    _audit(db, user, case, request, "event")
    db.refresh(case)
    return _serialize(case, db)


@router.patch("/{case_id}/intraoperative", response_model=dict,
              dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def update_intraoperative(case_id: int, payload: SurgicalIntraopUpdate, request: Request,
                          db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status != "in_progress":
        raise HTTPException(409, "Intraoperative report is only editable during surgery")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(case, key, value)
    if case.incision_at and case.closure_at and case.closure_at < case.incision_at:
        raise HTTPException(422, "Closure time cannot precede incision time")
    _audit(db, user, case, request, "operative_report")
    db.refresh(case)
    return _serialize(case, db)


@router.post("/{case_id}/materials", status_code=201, response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def add_surgical_material(case_id: int, payload: SurgicalMaterialCreate, request: Request,
                          db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status not in {"in_progress", "recovery"}:
        raise HTTPException(409, "Materials can only be recorded during surgery or recovery")
    material = SurgicalMaterial(tenant_id=case.tenant_id, surgical_case_id=case.id,
                                recorded_by_id=user.id, **payload.model_dump())
    db.add(material)
    _audit(db, user, case, request, "material_record")
    db.refresh(case)
    return _serialize(case, db)


@router.post("/{case_id}/recovery", response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def record_recovery(case_id: int, payload: SurgicalRecoveryCreate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status != "in_progress":
        raise HTTPException(409, "Only an active surgery can enter recovery")
    if not case.operative_report or not case.closure_at:
        raise HTTPException(409, "Complete the operative report and record closure before recovery")
    existing = db.query(SurgicalRecovery).filter(
        SurgicalRecovery.surgical_case_id == case.id, SurgicalRecovery.tenant_id == case.tenant_id,
    ).first()
    if existing:
        raise HTTPException(409, "Recovery record already exists")
    db.add(SurgicalRecovery(tenant_id=case.tenant_id, surgical_case_id=case.id,
                            recorded_by_id=user.id, **payload.model_dump()))
    case.status = "recovery"
    case.ended_at = datetime.now(timezone.utc)
    _audit(db, user, case, request, "recovery")
    db.refresh(case)
    return _serialize(case, db)



@router.patch("/{case_id}/recovery", response_model=dict,
              dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def update_recovery(case_id: int, payload: SurgicalRecoveryCreate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    if case.status != "recovery":
        raise HTTPException(409, "Recovery can only be updated during the recovery stage")
    recovery = db.query(SurgicalRecovery).filter(
        SurgicalRecovery.surgical_case_id == case.id, SurgicalRecovery.tenant_id == case.tenant_id,
    ).with_for_update().first()
    if not recovery:
        raise HTTPException(404, "Recovery assessment not found")
    for key, value in payload.model_dump().items():
        setattr(recovery, key, value)
    _audit(db, user, case, request, "recovery_update")
    db.refresh(case)
    return _serialize(case, db)

@router.post("/{case_id}/complete", response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def complete_surgery(case_id: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    case = _case(case_id, user, db, lock=True)
    recovery = db.query(SurgicalRecovery).filter(
        SurgicalRecovery.surgical_case_id == case.id, SurgicalRecovery.tenant_id == case.tenant_id,
    ).first()
    if case.status != "recovery" or not recovery or not recovery.discharge_ready:
        raise HTTPException(409, "Recovery assessment and discharge readiness are required")
    case.status = "completed"
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == case.encounter_id,
        ClinicalEncounter.tenant_id == case.tenant_id,
    ).with_for_update().first()
    if not encounter or encounter.patient_id != case.patient_id:
        raise HTTPException(409, "Linked clinical encounter is no longer valid")
    encounter.status = "completed"
    encounter.ended_at = datetime.now(timezone.utc)
    encounter.closed_at = encounter.ended_at
    encounter.closed_by_id = user.id
    if case.appointment_id:
        appointment = db.query(Appointment).filter(
            Appointment.id == case.appointment_id, Appointment.tenant_id == case.tenant_id,
        ).with_for_update().first()
        if not appointment or appointment.patient_id != case.patient_id:
            raise HTTPException(409, "Linked appointment is no longer valid")
        if appointment.status != AppointmentStatus.CHECKED_IN.value:
            raise HTTPException(409, "Linked appointment must remain checked in until surgical completion")
        appointment.status = AppointmentStatus.COMPLETED.value
    _audit(db, user, case, request, "complete")
    db.refresh(case)
    return _serialize(case, db)
