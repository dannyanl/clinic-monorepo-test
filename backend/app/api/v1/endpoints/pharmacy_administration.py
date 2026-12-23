"""Immutable medication administration record for inpatient, emergency and perioperative care.

An administration must be traceable to a prescription item and a dispensed lot.
This endpoint records clinical execution only; it does not prescribe, calculate doses,
or authorize administration outside the responsible professional's judgement.
"""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import (
    PharmacyMedicationAdministration, PharmacyPrescription,
    PharmacyPrescriptionItem, PharmacyPrescriptionReview, PharmacyProduct,
    PharmacyDispense, PharmacyDispenseLine, InpatientAdmission,
    EmergencyVisit, SurgicalCase, User,
)

router = APIRouter()
READ = Depends(require_permission("pharmacy_prescriptions", "read", "admin", "doctor", "nurse", "pharmacist"))
WRITE = Depends(require_permission("pharmacy_prescriptions", "write", "admin", "doctor", "nurse", "pharmacist"))
VALID_STATUSES = {"administered", "held", "refused", "omitted", "not_given"}


def _tenant(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "An active clinic context is required")
    return user.tenant_id


def _aware(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(422, f"{field} must include a timezone")
    return value.astimezone(timezone.utc)


class AdministrationIn(BaseModel):
    prescription_item_id: int
    dispense_line_id: int
    scheduled_for: datetime
    status: str
    dose: str = Field(min_length=1, max_length=160)
    route: str | None = Field(default=None, max_length=80)
    administration_site: str | None = Field(default=None, max_length=120)
    administered_at: datetime | None = None
    reason: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    inpatient_admission_id: int | None = None
    emergency_visit_id: int | None = None
    surgical_case_id: int | None = None
    witness_id: int | None = None
    client_request_id: str | None = Field(default=None, min_length=8, max_length=80)


def _context_patient(db: Session, tenant_id: int, payload: AdministrationIn) -> int:
    contexts = [
        ("inpatient_admission_id", InpatientAdmission),
        ("emergency_visit_id", EmergencyVisit),
        ("surgical_case_id", SurgicalCase),
    ]
    selected = [(name, model, getattr(payload, name)) for name, model in contexts if getattr(payload, name) is not None]
    if len(selected) != 1:
        raise HTTPException(422, "Exactly one clinical context is required: inpatient, emergency or surgery")
    name, model, value = selected[0]
    row = db.query(model).filter(model.id == value, model.tenant_id == tenant_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Clinical context not found in this clinic")
    if name == "inpatient_admission_id" and row.status != "admitted":
        raise HTTPException(409, "Medication cannot be administered to a discharged admission")
    if name == "emergency_visit_id" and row.status == "resolved":
        raise HTTPException(409, "Medication cannot be recorded against a resolved emergency visit")
    if name == "surgical_case_id" and row.status not in {"planned", "preoperative", "in_progress", "recovery"}:
        raise HTTPException(409, "Surgical case is not in an active perioperative state")
    return row.patient_id


def _serialize(row: PharmacyMedicationAdministration, db: Session) -> dict:
    item = db.query(PharmacyPrescriptionItem).filter_by(
        id=row.prescription_item_id, tenant_id=row.tenant_id
    ).first()
    product = db.query(PharmacyProduct).filter_by(
        id=item.product_id, tenant_id=row.tenant_id
    ).first() if item else None
    dispense_line = db.query(PharmacyDispenseLine).filter_by(
        id=row.dispense_line_id, tenant_id=row.tenant_id
    ).first()
    return {
        "id": row.id, "tenant_id": row.tenant_id, "prescription_id": row.prescription_id,
        "prescription_item_id": row.prescription_item_id, "patient_id": row.patient_id,
        "product_id": item.product_id if item else None,
        "product_name": product.name if product else None,
        "dispense_line_id": row.dispense_line_id, "batch_id": dispense_line.batch_id if dispense_line else None,
        "inpatient_admission_id": row.inpatient_admission_id,
        "emergency_visit_id": row.emergency_visit_id, "surgical_case_id": row.surgical_case_id,
        "scheduled_for": row.scheduled_for, "administered_at": row.administered_at,
        "status": row.status, "dose": row.dose, "route": row.route,
        "administration_site": row.administration_site, "reason": row.reason,
        "notes": row.notes, "recorded_by_id": row.recorded_by_id,
        "witness_id": row.witness_id, "client_request_id": row.client_request_id,
        "created_at": row.created_at,
    }


@router.get("/administrations", dependencies=[READ])
def list_administrations(
    patient_id: int | None = Query(default=None, ge=1),
    inpatient_admission_id: int | None = Query(default=None, ge=1),
    emergency_visit_id: int | None = Query(default=None, ge=1),
    surgical_case_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=300),
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    query = db.query(PharmacyMedicationAdministration).filter(
        PharmacyMedicationAdministration.tenant_id == tenant_id
    )
    for field, value in (
        ("patient_id", patient_id),
        ("inpatient_admission_id", inpatient_admission_id),
        ("emergency_visit_id", emergency_visit_id),
        ("surgical_case_id", surgical_case_id),
    ):
        if value is not None:
            query = query.filter(getattr(PharmacyMedicationAdministration, field) == value)
    rows = query.order_by(
        PharmacyMedicationAdministration.scheduled_for.desc(),
        PharmacyMedicationAdministration.id.desc(),
    ).limit(limit).all()
    for row in rows:
        log_phi(db, user_id=user.id, patient_id=row.patient_id, action="view",
                resource="pharmacy_medication_administration", resource_id=row.id,
                tenant_id=tenant_id, request=request)
    return [_serialize(row, db) for row in rows]


@router.post("/administrations", status_code=201, dependencies=[WRITE])
def record_administration(
    payload: AdministrationIn,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    if payload.status not in VALID_STATUSES:
        raise HTTPException(422, "Unsupported medication administration status")
    scheduled_for = _aware(payload.scheduled_for, "scheduled_for")
    administered_at = _aware(payload.administered_at, "administered_at") if payload.administered_at else None
    if payload.status == "administered" and administered_at is None:
        raise HTTPException(422, "administered_at is required when status is administered")
    if payload.status != "administered" and administered_at is not None:
        raise HTTPException(422, "administered_at must be empty for a non-administered dose")
    if payload.status != "administered" and not (payload.reason and payload.reason.strip()):
        raise HTTPException(422, "A reason is required for held, refused, omitted or not-given doses")
    if administered_at and administered_at < scheduled_for:
        raise HTTPException(422, "Administration time cannot precede the scheduled time")

    # Idempotency: repeated client retries return the existing event instead of
    # creating a duplicate dose record.
    if payload.client_request_id:
        existing = db.query(PharmacyMedicationAdministration).filter_by(
            tenant_id=tenant_id, client_request_id=payload.client_request_id
        ).first()
        if existing:
            return _serialize(existing, db)

    item = db.query(PharmacyPrescriptionItem).filter_by(
        id=payload.prescription_item_id, tenant_id=tenant_id
    ).with_for_update().first()
    if not item:
        raise HTTPException(404, "Prescription item not found")
    rx = db.query(PharmacyPrescription).filter_by(
        id=item.prescription_id, tenant_id=tenant_id, patient_id=item.prescription.patient_id
    ).with_for_update().first() if hasattr(item, "prescription") else db.query(PharmacyPrescription).filter_by(
        id=item.prescription_id, tenant_id=tenant_id
    ).with_for_update().first()
    if not rx or rx.status not in {"issued", "partially_dispensed", "dispensed"}:
        raise HTTPException(409, "Prescription is not active for medication administration")
    if rx.valid_until and rx.valid_until < datetime.now(timezone.utc).date():
        raise HTTPException(409, "Prescription has expired")
    review = db.query(PharmacyPrescriptionReview).filter_by(
        prescription_id=rx.id, tenant_id=tenant_id
    ).order_by(PharmacyPrescriptionReview.created_at.desc(), PharmacyPrescriptionReview.id.desc()).first()
    if not review or review.status not in {"cleared", "reviewed_with_warnings"}:
        raise HTTPException(409, "A cleared, current pharmacist review is required before administration")

    patient_id = _context_patient(db, tenant_id, payload)
    if patient_id != rx.patient_id:
        raise HTTPException(409, "Prescription patient does not match the clinical context")

    line = db.query(PharmacyDispenseLine).filter_by(
        id=payload.dispense_line_id, tenant_id=tenant_id,
        prescription_item_id=item.id,
    ).with_for_update().first()
    if not line:
        raise HTTPException(404, "Matching dispensed medication lot not found")
    dispense = db.query(PharmacyDispense).filter_by(
        id=line.dispense_id, tenant_id=tenant_id, prescription_id=rx.id
    ).first()
    if not dispense:
        raise HTTPException(409, "Dispensed lot does not belong to this prescription")
    already_administered = db.query(func.coalesce(func.sum(PharmacyMedicationAdministration.dose_quantity), 0)).filter(
        PharmacyMedicationAdministration.tenant_id == tenant_id,
        PharmacyMedicationAdministration.dispense_line_id == line.id,
        PharmacyMedicationAdministration.status == "administered",
    ).scalar() if hasattr(PharmacyMedicationAdministration, "dose_quantity") else Decimal("0")
    # Dose text is intentionally not converted to a numeric stock quantity. A
    # dispense line is linked for lot traceability; inventory was decremented
    # once at dispensing and is never decremented again by the MAR.
    product = db.query(PharmacyProduct).filter_by(id=item.product_id, tenant_id=tenant_id).first()
    if product and product.controlled_substance and not payload.witness_id:
        raise HTTPException(422, "A second authorized witness is required for controlled medication")
    if payload.witness_id:
        witness = db.query(User).filter_by(id=payload.witness_id, tenant_id=tenant_id, is_active=True).first()
        if not witness or witness.id == user.id or witness.role not in {"admin", "doctor", "nurse", "pharmacist"}:
            raise HTTPException(422, "Witness must be a different active clinical professional in this clinic")

    row = PharmacyMedicationAdministration(
        tenant_id=tenant_id, prescription_id=rx.id, prescription_item_id=item.id,
        patient_id=patient_id, inpatient_admission_id=payload.inpatient_admission_id,
        emergency_visit_id=payload.emergency_visit_id, surgical_case_id=payload.surgical_case_id,
        dispense_line_id=line.id, scheduled_for=scheduled_for, administered_at=administered_at,
        status=payload.status, dose=payload.dose.strip(), route=payload.route,
        administration_site=payload.administration_site, reason=payload.reason.strip() if payload.reason else None,
        notes=payload.notes.strip() if payload.notes else None, recorded_by_id=user.id,
        witness_id=payload.witness_id, client_request_id=payload.client_request_id,
    )
    db.add(row)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        if payload.client_request_id:
            existing = db.query(PharmacyMedicationAdministration).filter_by(
                tenant_id=tenant_id, client_request_id=payload.client_request_id
            ).first()
            if existing:
                return _serialize(existing, db)
        raise HTTPException(409, "Medication administration could not be recorded; verify the request and retry") from exc
    db.refresh(row)
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action="edit",
            resource="pharmacy_medication_administration", resource_id=row.id,
            tenant_id=tenant_id, request=request)
    log_activity(db, user_id=user.id, action="pharmacy.medication_administration.record",
                 entity="pharmacy_medication_administration", entity_id=row.id,
                 metadata={"status": row.status, "prescription_id": rx.id}, request=request)
    return _serialize(row, db)
