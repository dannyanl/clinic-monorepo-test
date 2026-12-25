from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, Patient, User
from app.models.clinical import (
    ClinicalEncounter, ClinicalDiagnosis, ClinicalOrder, ClinicalProcedure, ClinicalReferral, ClinicalVital,
)
from app.schemas.clinical import (
    ClinicalEncounterCreate, ClinicalEncounterOut, ClinicalConsultationUpdate, ClinicalVitalCreate,
)

router = APIRouter()
READ_ROLES = ("doctor", "admin", "receptionist")
WRITE_ROLES = ("doctor", "admin")


def _patient(patient_id: int, user: User, db: Session) -> Patient:
    patient = db.query(Patient).filter(
        Patient.id == patient_id, Patient.deleted_at.is_(None),
    ).first()
    if (not patient or not patient.user or patient.user.deleted_at is not None
            or patient.user.tenant_id != patient.tenant_id):
        raise HTTPException(404, "Patient not found")
    if user.role == "patient":
        if patient.user_id != user.id or patient.tenant_id != user.tenant_id:
            raise HTTPException(403, "Forbidden")
    else:
        assert_own_tenant(user, patient.tenant_id, db)
    return patient


def _doctor(user: User, db: Session, doctor_id: int | None, tenant_id: int) -> Doctor:
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
    else:
        doctor = db.get(Doctor, doctor_id) if doctor_id else None
    if not doctor:
        raise HTTPException(403 if user.role == "doctor" else 400, "Doctor profile or doctor_id required")
    if doctor.tenant_id != tenant_id:
        raise HTTPException(409, "Doctor and patient must belong to the same clinic")
    assert_own_tenant(user, doctor.tenant_id, db)
    return doctor


def _serialize(encounter: ClinicalEncounter) -> dict:
    return {
        **ClinicalEncounterOut.model_validate(encounter).model_dump(),
        "diagnoses": [
            {"id": x.id, "code_system": x.code_system, "code": x.code, "display": x.display,
             "is_primary": x.is_primary, "clinical_status": x.clinical_status}
            for x in encounter._diagnoses
        ],
        "orders": [
            {"id": x.id, "order_type": x.order_type, "status": x.status, "priority": x.priority,
             "code": x.code, "description": x.description, "instructions": x.instructions,
             "due_at": x.due_at, "result_summary": x.result_summary}
            for x in encounter._orders
        ],
        "procedures": [
            {"id": x.id, "order_id": x.order_id, "name": x.name, "code": x.code, "status": x.status,
             "scheduled_at": x.scheduled_at, "performed_at": x.performed_at, "notes": x.notes}
            for x in encounter._procedures
        ],
        "referrals": [
            {"id": x.id, "specialty_id": x.specialty_id, "referred_to": x.referred_to,
             "reason": x.reason, "urgency": x.urgency, "status": x.status}
            for x in encounter._referrals
        ],
        "vitals": [
            {"id": x.id, "systolic_bp": x.systolic_bp, "diastolic_bp": x.diastolic_bp,
             "heart_rate": x.heart_rate, "respiratory_rate": x.respiratory_rate,
             "temperature_c": float(x.temperature_c) if x.temperature_c is not None else None,
             "oxygen_saturation": float(x.oxygen_saturation) if x.oxygen_saturation is not None else None,
             "weight_kg": float(x.weight_kg) if x.weight_kg is not None else None,
             "height_cm": float(x.height_cm) if x.height_cm is not None else None,
             "pain_score": x.pain_score, "notes": x.notes, "recorded_at": x.recorded_at}
            for x in encounter._vitals
        ],
    }


def _load_children(encounter: ClinicalEncounter, db: Session) -> None:
    encounter._diagnoses = db.query(ClinicalDiagnosis).filter(
        ClinicalDiagnosis.encounter_id == encounter.id,
        ClinicalDiagnosis.tenant_id == encounter.tenant_id,
    ).all()
    encounter._orders = db.query(ClinicalOrder).filter(
        ClinicalOrder.encounter_id == encounter.id,
        ClinicalOrder.tenant_id == encounter.tenant_id,
    ).all()
    encounter._procedures = db.query(ClinicalProcedure).filter(
        ClinicalProcedure.encounter_id == encounter.id,
        ClinicalProcedure.tenant_id == encounter.tenant_id,
    ).all()
    encounter._referrals = db.query(ClinicalReferral).filter(
        ClinicalReferral.encounter_id == encounter.id,
        ClinicalReferral.tenant_id == encounter.tenant_id,
    ).all()
    encounter._vitals = db.query(ClinicalVital).filter(
        ClinicalVital.encounter_id == encounter.id,
        ClinicalVital.tenant_id == encounter.tenant_id,
    ).order_by(ClinicalVital.recorded_at.desc()).all()


@router.get("", response_model=list[dict],
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def list_encounters(
    patient_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    query = db.query(ClinicalEncounter).filter(ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)))
    if patient_id:
        patient = _patient(patient_id, user, db)
        query = query.filter(ClinicalEncounter.patient_id == patient.id)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(ClinicalEncounter.doctor_id == doctor.id)
    rows = query.order_by(ClinicalEncounter.created_at.desc()).limit(limit).all()
    result = []
    for row in rows:
        _load_children(row, db)
        result.append(_serialize(row))
    # Every returned patient chart is PHI. Audit all patients, not only filtered requests.
    patient_accesses = sorted({(row.patient_id, row.tenant_id) for row in rows})
    log_phi_batch(
        db, user_id=user.id,
        accesses=[{"patient_id": pid, "tenant_id": tenant_id} for pid, tenant_id in patient_accesses],
        action="view", resource="clinical_encounter_list", request=request,
    )
    return result


@router.get("/{encounter_id}", response_model=dict,
            dependencies=[Depends(require_permission("medical_records", "read", *READ_ROLES))])
def get_encounter(
    encounter_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    query = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(ClinicalEncounter.doctor_id == doctor.id)
    encounter = query.first()
    if not encounter:
        raise HTTPException(404, "Clinical encounter not found")
    _load_children(encounter, db)
    log_phi(
        db, user_id=user.id, patient_id=encounter.patient_id, action="view",
        resource="clinical_encounter", resource_id=encounter.id,
        tenant_id=encounter.tenant_id, request=request,
    )
    return _serialize(encounter)


@router.post("", status_code=201, response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def create_encounter(
    payload: ClinicalEncounterCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    patient = _patient(payload.patient_id, user, db)
    doctor = _doctor(user, db, payload.doctor_id, patient.tenant_id)

    if user.role == "doctor" and payload.appointment_id is None:
        prior = db.query(Appointment.id).filter(
            Appointment.patient_id == patient.id, Appointment.doctor_id == doctor.id,
            Appointment.tenant_id == patient.tenant_id, Appointment.deleted_at.is_(None),
            Appointment.status.in_([
                AppointmentStatus.CHECKED_IN.value,
                AppointmentStatus.COMPLETED.value,
            ]),
        ).first()
        if not prior:
            raise HTTPException(403, "Doctors may only open encounters for patients assigned through their appointments")

    if payload.location_id is not None:
        from app.models import Location
        location = db.query(Location).filter(
            Location.id == payload.location_id, Location.tenant_id == patient.tenant_id,
        ).first()
        if not location:
            raise HTTPException(404, "Clinic location not found")

    appointment = None
    if payload.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == payload.appointment_id,
            Appointment.tenant_id == patient.tenant_id,
            Appointment.deleted_at.is_(None),
        ).with_for_update().first()
        if not appointment:
            raise HTTPException(404, "Appointment not found")
        if appointment.patient_id != patient.id or appointment.doctor_id != doctor.id:
            raise HTTPException(409, "Appointment does not match this patient and doctor")
        if appointment.status not in {
            AppointmentStatus.CHECKED_IN.value, AppointmentStatus.COMPLETED.value,
        }:
            raise HTTPException(409, "The patient must be checked in before the consultation starts")
        if db.query(ClinicalEncounter.id).filter(ClinicalEncounter.appointment_id == appointment.id).first():
            raise HTTPException(409, "An encounter already exists for this appointment")

    if any(x.is_primary for x in payload.diagnoses) and sum(x.is_primary for x in payload.diagnoses) > 1:
        raise HTTPException(422, "Only one diagnosis may be marked as primary")
    for referral in payload.referrals:
        if referral.specialty_id is not None:
            from app.models import Specialty
            if not db.query(Specialty.id).filter(Specialty.id == referral.specialty_id).first():
                raise HTTPException(404, "Referral specialty not found")

    encounter = ClinicalEncounter(
        tenant_id=patient.tenant_id, patient_id=patient.id, doctor_id=doctor.id,
        appointment_id=payload.appointment_id, location_id=payload.location_id,
        encounter_type=payload.encounter_type, status=payload.status,
        started_at=payload.started_at or (datetime.now(timezone.utc) if payload.status == "in_progress" else None),
        chief_complaint=payload.chief_complaint,
        clinical_summary=payload.clinical_summary, assessment=payload.assessment,
        treatment_plan=payload.treatment_plan, follow_up_at=payload.follow_up_at,
        history_present_illness=payload.history_present_illness,
        medical_history=payload.medical_history, surgical_history=payload.surgical_history,
        family_history=payload.family_history, medication_history=payload.medication_history,
        physical_exam=payload.physical_exam, patient_instructions=payload.patient_instructions,
        follow_up_plan=payload.follow_up_plan,
        created_by_id=user.id,
    )
    db.add(encounter)
    db.flush()
    for item in payload.diagnoses:
        db.add(ClinicalDiagnosis(
            encounter_id=encounter.id, tenant_id=patient.tenant_id,
            code_system=item.code_system, code=item.code, display=item.display,
            is_primary=item.is_primary,
        ))
    created_orders = []
    for item in payload.orders:
        order = ClinicalOrder(
            encounter_id=encounter.id, tenant_id=patient.tenant_id, patient_id=patient.id,
            order_type=item.order_type, priority=item.priority, code=item.code,
            description=item.description, instructions=item.instructions,
            requested_by_id=user.id, due_at=item.due_at,
        )
        db.add(order)
        db.flush()
        created_orders.append(order)
    for item in payload.procedures:
        linked_order = created_orders[item.order_index] if item.order_index is not None and item.order_index < len(created_orders) else None
        if item.order_index is not None and linked_order is None:
            raise HTTPException(422, "Procedure order_index does not reference an order in this encounter")
        db.add(ClinicalProcedure(
            encounter_id=encounter.id, tenant_id=patient.tenant_id,
            order_id=linked_order.id if linked_order else None, code=item.code,
            name=item.name, scheduled_at=item.scheduled_at, notes=item.notes,
        ))
    for item in payload.referrals:
        db.add(ClinicalReferral(
            encounter_id=encounter.id, tenant_id=patient.tenant_id, patient_id=patient.id,
            specialty_id=item.specialty_id, referred_to=item.referred_to,
            reason=item.reason, urgency=item.urgency,
        ))
    _load_children(encounter, db)
    log_phi(db, user_id=user.id, patient_id=patient.id, action="edit",
            resource="clinical_encounter", resource_id=encounter.id,
            tenant_id=patient.tenant_id, request=request)
    db.refresh(encounter)
    _load_children(encounter, db)
    return _serialize(encounter)



def _editable_encounter(encounter_id: int, user: User, db: Session) -> ClinicalEncounter:
    query = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update()
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id,
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        query = query.filter(ClinicalEncounter.doctor_id == doctor.id)
    encounter = query.first()
    if not encounter:
        raise HTTPException(404, "Clinical encounter not found")
    if encounter.status == "completed" or encounter.closed_at is not None:
        raise HTTPException(409, "Completed consultations are locked")
    return encounter


@router.patch("/{encounter_id}/consultation", response_model=dict,
              dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def update_consultation(
    encounter_id: int,
    payload: ClinicalConsultationUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    encounter = _editable_encounter(encounter_id, user, db)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No consultation changes supplied")
    for field, value in changes.items():
        setattr(encounter, field, value)
    if encounter.status == "draft":
        encounter.status = "in_progress"
        encounter.started_at = encounter.started_at or datetime.now(timezone.utc)
    log_phi(
        db, user_id=user.id, patient_id=encounter.patient_id, action="edit",
        resource="clinical_consultation", resource_id=encounter.id,
        tenant_id=encounter.tenant_id, request=request,
    )
    db.flush()
    db.refresh(encounter)
    _load_children(encounter, db)
    return _serialize(encounter)


@router.post("/{encounter_id}/vitals", status_code=201, response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def record_vitals(
    encounter_id: int,
    payload: ClinicalVitalCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    encounter = _editable_encounter(encounter_id, user, db)
    vital = ClinicalVital(
        encounter_id=encounter.id, tenant_id=encounter.tenant_id,
        recorded_by_id=user.id, **payload.model_dump(),
    )
    db.add(vital)
    db.flush()
    if encounter.status == "draft":
        encounter.status = "in_progress"
        encounter.started_at = encounter.started_at or datetime.now(timezone.utc)
    log_phi(
        db, user_id=user.id, patient_id=encounter.patient_id, action="edit",
        resource="clinical_vitals", resource_id=vital.id,
        tenant_id=encounter.tenant_id, request=request,
    )
    db.flush()
    _load_children(encounter, db)
    return _serialize(encounter)


@router.post("/{encounter_id}/close", response_model=dict,
             dependencies=[Depends(require_permission("medical_records", "write", *WRITE_ROLES))])
def close_consultation(
    encounter_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    encounter = _editable_encounter(encounter_id, user, db)
    missing = [
        field for field in ("chief_complaint", "assessment", "treatment_plan")
        if not (getattr(encounter, field) or "").strip()
    ]
    if missing:
        raise HTTPException(
            409,
            {"message": "Consultation documentation is incomplete", "missing_fields": missing},
        )
    appointment = None
    if encounter.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == encounter.appointment_id,
            Appointment.tenant_id == encounter.tenant_id,
        ).with_for_update().first()
        if (not appointment or appointment.patient_id != encounter.patient_id
                or appointment.doctor_id != encounter.doctor_id):
            raise HTTPException(409, "Linked appointment is no longer valid")
        if appointment.status != AppointmentStatus.CHECKED_IN.value:
            raise HTTPException(409, "The linked appointment must be checked in before consultation closure")
    now = datetime.now(timezone.utc)
    encounter.status = "completed"
    encounter.ended_at = now
    encounter.closed_at = now
    encounter.closed_by_id = user.id
    if appointment is not None:
        appointment.status = AppointmentStatus.COMPLETED.value
    # Persist the clinical closure and its PHI audit event before any secondary audit write.
    log_phi(
        db, user_id=user.id, patient_id=encounter.patient_id, action="close",
        resource="clinical_consultation", resource_id=encounter.id,
        tenant_id=encounter.tenant_id, request=request,
    )
    if appointment is not None:
        log_phi(
            db, user_id=user.id, patient_id=encounter.patient_id, action="update",
            resource="appointment", resource_id=appointment.id,
            tenant_id=encounter.tenant_id, request=request,
        )
    db.flush()
    db.refresh(encounter)
    _load_children(encounter, db)
    return _serialize(encounter)
