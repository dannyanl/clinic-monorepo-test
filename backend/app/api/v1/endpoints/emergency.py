from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from sqlalchemy import case, or_
from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, ClinicalEncounter, Doctor, InpatientAdmission, Patient, SurgicalCase, User
from app.models.emergency import EmergencyEvent, EmergencyVisit
from app.schemas.emergency import EmergencyVisitCreate, EmergencyTriageUpdate, EmergencyStart, EmergencyEventCreate, EmergencyDisposition

router = APIRouter()
READ = ("admin", "doctor", "receptionist", "nurse")
TRIAGE = ("admin", "doctor", "nurse")
WRITE = ("admin", "doctor", "nurse")


def _aware(value):
    value = value or datetime.now(timezone.utc)
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(422, "Date/time must include a timezone")
    return value.astimezone(timezone.utc)


def _db_utc(value):
    # Some PostgreSQL timestamp columns are returned as naive datetimes by the driver.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _visit(visit_id, user, db, lock=False):
    q = db.query(EmergencyVisit).filter(
        EmergencyVisit.id == visit_id,
        EmergencyVisit.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.filter(or_(EmergencyVisit.assigned_doctor_id == doctor.id, EmergencyVisit.assigned_doctor_id.is_(None)))
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row:
        raise HTTPException(404, "Emergency visit not found")
    return row


def _audit(db, user, row, request, action, resource="emergency_visit"):
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action=action,
            resource=resource, resource_id=row.id, tenant_id=row.tenant_id, request=request)


def _out(row, db):
    events = db.query(EmergencyEvent).filter(
        EmergencyEvent.visit_id == row.id, EmergencyEvent.tenant_id == row.tenant_id
    ).order_by(EmergencyEvent.occurred_at.asc(), EmergencyEvent.id.asc()).all()
    return {
        "id": row.id, "encounter_id": row.encounter_id, "patient_id": row.patient_id,
        "triage_system": row.triage_system, "acuity": row.acuity, "status": row.status,
        "chief_complaint": row.chief_complaint, "triage_notes": row.triage_notes,
        "arrival_at": row.arrival_at, "triaged_at": row.triaged_at,
        "assigned_doctor_id": row.assigned_doctor_id, "started_at": row.started_at,
        "disposition": row.disposition, "disposition_notes": row.disposition_notes,
        "closed_at": row.closed_at,
        "events": [{"id": e.id, "event_type": e.event_type, "description": e.description,
                    "acuity": e.acuity, "occurred_at": e.occurred_at, "created_by_id": e.created_by_id} for e in events],
    }


@router.post("/visits", status_code=201, dependencies=[Depends(require_permission("medical_records", "write", *TRIAGE))])
def create_visit(payload: EmergencyVisitCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == payload.encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not encounter or encounter.encounter_type != "emergency":
        raise HTTPException(404, "Open emergency encounter not found")
    if encounter.status == "completed":
        raise HTTPException(409, "Completed encounter cannot enter the emergency queue")
    if db.query(EmergencyVisit.id).filter(EmergencyVisit.encounter_id == encounter.id).first():
        raise HTTPException(409, "Emergency encounter already has a visit")
    patient = db.query(Patient).filter(
        Patient.id == encounter.patient_id, Patient.tenant_id == encounter.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if (not patient or not patient.user or patient.user.deleted_at is not None
            or patient.user.tenant_id != patient.tenant_id):
        raise HTTPException(404, "Patient not found")
    assert_own_tenant(user, encounter.tenant_id, db)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == encounter.tenant_id,
        ).first()
        if not doctor or encounter.doctor_id != doctor.id:
            raise HTTPException(403, "Doctors may only register emergency visits for their own encounters")
    now = _aware(payload.arrival_at)
    row = EmergencyVisit(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, patient_id=patient.id,
        triage_system=payload.triage_system.strip(), acuity=payload.acuity,
        chief_complaint=payload.chief_complaint.strip(),
        triage_notes=payload.triage_notes.strip() if payload.triage_notes else None,
        arrival_at=now, triaged_at=now, triaged_by_id=user.id, created_by_id=user.id,
    )
    db.add(row)
    db.flush()
    db.add(EmergencyEvent(tenant_id=row.tenant_id, visit_id=row.id, event_type="triage",
                          description="Initial triage recorded", acuity=row.acuity,
                          created_by_id=user.id, occurred_at=now))
    db.commit()
    db.refresh(row)
    _audit(db, user, row, request, "create")
    return _out(row, db)


@router.get("/visits", response_model=list[dict], dependencies=[Depends(require_permission("medical_records", "read", *READ))])
def list_visits(status: str | None = Query(default=None, pattern="^(waiting|in_treatment|observation|resolved)$"),
                limit: int = Query(default=100, ge=1, le=200), request: Request = None,
                db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    q = db.query(EmergencyVisit).filter(EmergencyVisit.tenant_id.in_(tenant_scope_ids(user, db)))
    if status:
        q = q.filter(EmergencyVisit.status == status)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.filter(or_(EmergencyVisit.assigned_doctor_id == doctor.id, EmergencyVisit.assigned_doctor_id.is_(None)))
    rows = q.order_by(case((EmergencyVisit.status == "waiting", 0), (EmergencyVisit.status == "in_treatment", 1), (EmergencyVisit.status == "observation", 2), else_=3), EmergencyVisit.acuity.asc(), EmergencyVisit.arrival_at.asc()).limit(limit).all()
    for row in rows:
        _audit(db, user, row, request, "view", "emergency_queue")
    return [_out(row, db) for row in rows]


@router.post("/visits/{visit_id}/retriage", dependencies=[Depends(require_permission("medical_records", "write", *TRIAGE))])
def retriage(visit_id: int, payload: EmergencyTriageUpdate, request: Request,
             db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _visit(visit_id, user, db, True)
    if row.status == "resolved":
        raise HTTPException(409, "Resolved emergency visit cannot be re-triaged")
    now = _aware(payload.occurred_at)
    if now < _db_utc(row.arrival_at):
        raise HTTPException(422, "Reassessment cannot predate arrival")
    row.triage_system, row.acuity = payload.triage_system.strip(), payload.acuity
    row.triage_notes = payload.triage_notes.strip()
    row.triaged_at, row.triaged_by_id = now, user.id
    db.add(EmergencyEvent(tenant_id=row.tenant_id, visit_id=row.id, event_type="reassessment",
                          description=payload.triage_notes.strip(), acuity=payload.acuity,
                          created_by_id=user.id, occurred_at=now))
    db.commit()
    db.refresh(row)
    _audit(db, user, row, request, "update", "emergency_triage")
    return _out(row, db)


@router.post("/visits/{visit_id}/start", dependencies=[Depends(require_permission("medical_records", "write", *WRITE))])
def start_treatment(visit_id: int, payload: EmergencyStart, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _visit(visit_id, user, db, True)
    if row.status != "waiting":
        raise HTTPException(409, "Only waiting visits can start treatment")
    doctor = db.query(Doctor).filter(
        Doctor.id == (payload.assigned_doctor_id or (db.query(Doctor.id).filter(Doctor.user_id == user.id).scalar() if user.role == "doctor" else None)),
        Doctor.tenant_id == row.tenant_id,
    ).first()
    if not doctor:
        raise HTTPException(422, "A treating doctor in this clinic is required")
    if user.role == "doctor" and doctor.user_id != user.id:
        raise HTTPException(403, "Doctors may only take their own cases")
    now = datetime.now(timezone.utc)
    row.status, row.assigned_doctor_id, row.started_at = "in_treatment", doctor.id, now
    db.add(EmergencyEvent(tenant_id=row.tenant_id, visit_id=row.id, event_type="treatment",
                          description="Treatment started", created_by_id=user.id, occurred_at=now))
    db.commit()
    db.refresh(row)
    _audit(db, user, row, request, "update", "emergency_treatment")
    return _out(row, db)


@router.post("/visits/{visit_id}/events", status_code=201, dependencies=[Depends(require_permission("medical_records", "write", *WRITE))])
def add_event(visit_id: int, payload: EmergencyEventCreate, request: Request,
              db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _visit(visit_id, user, db, True)
    if row.status not in {"in_treatment", "observation"}:
        raise HTTPException(409, "Events require an active treatment or observation visit")
    now = _aware(payload.occurred_at)
    if now < _db_utc(row.arrival_at):
        raise HTTPException(422, "Event cannot predate arrival")
    if payload.event_type == "observation":
        row.status = "observation"
    db.add(EmergencyEvent(tenant_id=row.tenant_id, visit_id=row.id, event_type=payload.event_type,
                          description=payload.description.strip(), created_by_id=user.id, occurred_at=now))
    db.commit()
    db.refresh(row)
    _audit(db, user, row, request, "update", "emergency_event")
    return _out(row, db)


@router.post("/visits/{visit_id}/disposition", dependencies=[Depends(require_permission("medical_records", "write", "admin", "doctor"))])
def close_visit(visit_id: int, payload: EmergencyDisposition, request: Request,
                db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _visit(visit_id, user, db, True)
    if row.status == "resolved":
        raise HTTPException(409, "Emergency visit is already resolved")
    if row.status == "waiting" and payload.disposition != "left_without_being_seen":
        raise HTTPException(409, "A visit must be assessed before disposition")
    if payload.disposition == "admitted":
        admission = db.query(InpatientAdmission.id).filter(
            InpatientAdmission.encounter_id == row.encounter_id,
            InpatientAdmission.tenant_id == row.tenant_id,
            InpatientAdmission.status == "admitted",
        ).first()
        if not admission:
            raise HTTPException(409, "Create the linked inpatient admission before choosing admitted")
    if payload.disposition == "surgery":
        case = db.query(SurgicalCase.id).filter(
            SurgicalCase.patient_id == row.patient_id,
            SurgicalCase.tenant_id == row.tenant_id,
            SurgicalCase.status.in_(("planned", "preop_ready", "in_progress", "recovery")),
        ).first()
        if not case:
            raise HTTPException(409, "Create a surgical case for this patient before choosing surgery")
    now = _aware(payload.closed_at)
    if now < _db_utc(row.arrival_at):
        raise HTTPException(422, "Disposition cannot predate arrival")
    row.status, row.disposition = "resolved", payload.disposition
    row.disposition_notes, row.closed_at, row.closed_by_id = payload.disposition_notes.strip(), now, user.id
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == row.encounter_id, ClinicalEncounter.tenant_id == row.tenant_id
    ).with_for_update().first()
    # Keep the emergency encounter open during an inpatient stay: phase 30 owns its final closure.
    if encounter and encounter.status != "completed" and payload.disposition != "admitted":
        if encounter.appointment_id is not None:
            appointment = db.query(Appointment).filter(
                Appointment.id == encounter.appointment_id,
                Appointment.tenant_id == row.tenant_id,
            ).with_for_update().first()
            if (not appointment or appointment.patient_id != row.patient_id
                    or appointment.doctor_id != encounter.doctor_id):
                raise HTTPException(409, "Linked appointment is no longer valid")
            if appointment.status != AppointmentStatus.CHECKED_IN.value:
                raise HTTPException(409, "Linked appointment must be checked in before emergency closure")
            appointment.status = AppointmentStatus.COMPLETED.value
        encounter.status, encounter.ended_at, encounter.closed_at, encounter.closed_by_id = "completed", now, now, user.id
    db.add(EmergencyEvent(tenant_id=row.tenant_id, visit_id=row.id, event_type="disposition",
                          description=payload.disposition + ": " + payload.disposition_notes.strip(),
                          created_by_id=user.id, occurred_at=now))
    db.commit()
    db.refresh(row)
    _audit(db, user, row, request, "update", "emergency_disposition")
    return _out(row, db)
