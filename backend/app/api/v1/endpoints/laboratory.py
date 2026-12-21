from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import ClinicalEncounter, ClinicalOrder, User
from app.models.laboratory import LabEvent, LabOrder, LabResult, LabSpecimen, LabTest
from app.schemas.laboratory import (
    LabTestCreate, LabOrderCreate, LabSpecimenCollect, LabSpecimenReceive,
    LabResultCreate, LabResultAmendment, LabOrderCancel,
)

router = APIRouter()
READ = ("admin", "doctor", "nurse")
WRITE = ("admin", "doctor", "nurse")
VERIFY = ("admin", "doctor")


def _now():
    return datetime.now(timezone.utc)


def _aware(value):
    value = value or _now()
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(422, "Date/time must include a timezone")
    return value.astimezone(timezone.utc)


def _db_utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _audit(db, user, order, request, action, resource="laboratory_order"):
    log_phi(db, user_id=user.id, patient_id=order.patient_id, action=action,
            resource=resource, resource_id=order.id, tenant_id=order.tenant_id, request=request)


def _order(order_id, user, db, lock=False):
    q = db.query(LabOrder).filter(
        LabOrder.id == order_id,
        LabOrder.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        from app.models import Doctor
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.join(ClinicalEncounter, ClinicalEncounter.id == LabOrder.encounter_id).filter(
            ClinicalEncounter.doctor_id == doctor.id
        )
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row:
        raise HTTPException(404, "Laboratory order not found")
    assert_own_tenant(user, row.tenant_id, db)
    return row


def _serialize(row, db):
    test = db.query(LabTest).filter(LabTest.id == row.test_id, LabTest.tenant_id == row.tenant_id).first()
    specimen = db.query(LabSpecimen).filter(LabSpecimen.order_id == row.id, LabSpecimen.tenant_id == row.tenant_id).first()
    results = db.query(LabResult).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id
    ).order_by(LabResult.created_at.asc(), LabResult.id.asc()).all()
    return {
        "id": row.id, "encounter_id": row.encounter_id, "clinical_order_id": row.clinical_order_id,
        "patient_id": row.patient_id, "test_id": row.test_id, "requested_by_id": row.requested_by_id,
        "test": {"code": test.code, "name": test.name, "specimen_type": test.specimen_type,
                 "unit": test.unit, "reference_range": test.reference_range} if test else None,
        "priority": row.priority, "status": row.status, "instructions": row.instructions,
        "created_at": row.created_at,
        "specimen": None if not specimen else {
            "id": specimen.id, "barcode": specimen.barcode, "specimen_type": specimen.specimen_type,
            "status": specimen.status, "collected_at": specimen.collected_at,
            "collected_by_id": specimen.collected_by_id, "received_at": specimen.received_at,
            "received_by_id": specimen.received_by_id, "rejection_reason": specimen.rejection_reason,
        },
        "results": [{
            "id": x.id, "value_text": x.value_text, "numeric_value": float(x.numeric_value) if x.numeric_value is not None else None,
            "unit": x.unit, "reference_range": x.reference_range, "abnormal_flag": x.abnormal_flag,
            "critical_flag": bool(x.critical_flag), "interpretation": x.interpretation,
            "status": x.status, "amendment_reason": x.amendment_reason,
            "amended_from_id": x.amended_from_id, "entered_by_id": x.entered_by_id,
            "verified_by_id": x.verified_by_id, "verified_at": x.verified_at, "created_at": x.created_at,
        } for x in results],
        "events": [{
            "id": event.id, "event_type": event.event_type, "description": event.description,
            "created_by_id": event.created_by_id, "occurred_at": event.occurred_at,
        } for event in db.query(LabEvent).filter(
            LabEvent.order_id == row.id, LabEvent.tenant_id == row.tenant_id
        ).order_by(LabEvent.occurred_at.asc(), LabEvent.id.asc()).all()],
    }


def _event(db, row, user, event_type, description, occurred_at=None):
    db.add(LabEvent(tenant_id=row.tenant_id, order_id=row.id, event_type=event_type,
                    description=description, created_by_id=user.id, occurred_at=occurred_at or _now()))


@router.get("/catalog", dependencies=[Depends(require_permission("laboratory", "read", *READ))])
def list_catalog(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    rows = db.query(LabTest).filter(
        LabTest.tenant_id.in_(tenant_scope_ids(user, db)), LabTest.is_active.is_(True)
    ).order_by(LabTest.name.asc()).all()
    for test in rows:
        log_phi(db, user_id=user.id, patient_id=None, action="view", resource="laboratory_test_catalog",
                resource_id=test.id, tenant_id=test.tenant_id, request=request)
    return [{"id": x.id, "code": x.code, "name": x.name, "specimen_type": x.specimen_type,
             "unit": x.unit, "reference_range": x.reference_range} for x in rows]


@router.post("/catalog", status_code=201, dependencies=[Depends(require_permission("laboratory", "write", "admin"))])
def create_catalog_test(payload: LabTestCreate, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    code = payload.code.strip().upper()
    if db.query(LabTest.id).filter(LabTest.tenant_id == user.tenant_id, LabTest.code == code).first():
        raise HTTPException(409, "A laboratory test with this code already exists")
    row = LabTest(tenant_id=user.tenant_id, code=code, name=payload.name.strip(),
                  specimen_type=payload.specimen_type.strip(), unit=payload.unit,
                  reference_range=payload.reference_range, is_active=True)
    db.add(row)
    db.flush()
    log_phi(db, user_id=user.id, patient_id=None, action="create", resource="laboratory_test_catalog",
            resource_id=row.id, tenant_id=row.tenant_id, request=request)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name, "specimen_type": row.specimen_type,
            "unit": row.unit, "reference_range": row.reference_range}


@router.post("/orders", status_code=201, dependencies=[Depends(require_permission("laboratory", "write", *WRITE))])
def create_order(payload: LabOrderCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == payload.encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not encounter or encounter.status == "completed":
        raise HTTPException(404, "Open clinical encounter not found")
    test = db.query(LabTest).filter(
        LabTest.id == payload.test_id, LabTest.tenant_id == encounter.tenant_id,
        LabTest.is_active.is_(True),
    ).first()
    if not test:
        raise HTTPException(404, "Active laboratory test not found")
    assert_own_tenant(user, encounter.tenant_id, db)
    if user.role == "doctor":
        from app.models import Doctor
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == encounter.tenant_id).first()
        if not doctor or encounter.doctor_id != doctor.id:
            raise HTTPException(403, "Doctors may only order tests for their own encounters")
    clinical_order = ClinicalOrder(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, patient_id=encounter.patient_id,
        order_type="laboratory", status="requested", priority=payload.priority,
        code=test.code, description=test.name, instructions=payload.instructions,
        requested_by_id=user.id,
    )
    db.add(clinical_order)
    db.flush()
    row = LabOrder(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id,
        clinical_order_id=clinical_order.id, patient_id=encounter.patient_id,
        test_id=test.id, priority=payload.priority, status="requested",
        instructions=payload.instructions, requested_by_id=user.id,
    )
    db.add(row)
    db.flush()
    _event(db, row, user, "ordered", "Laboratory test requested")
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action="create",
            resource="laboratory_order", resource_id=row.id, tenant_id=row.tenant_id, request=request)
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.get("/orders", dependencies=[Depends(require_permission("laboratory", "read", *READ))])
def list_orders(status: str | None = Query(default=None), limit: int = Query(default=100, ge=1, le=200),
                request: Request = None, db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    allowed = {"requested", "collection_pending", "collected", "received", "processing",
               "result_pending", "completed", "cancelled", "rejected"}
    if status and status not in allowed:
        raise HTTPException(422, "Unsupported laboratory order status")
    q = db.query(LabOrder).filter(LabOrder.tenant_id.in_(tenant_scope_ids(user, db)))
    if status:
        q = q.filter(LabOrder.status == status)
    if user.role == "doctor":
        from app.models import Doctor
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.join(ClinicalEncounter, ClinicalEncounter.id == LabOrder.encounter_id).filter(
            ClinicalEncounter.doctor_id == doctor.id
        )
    rows = q.order_by(LabOrder.created_at.desc()).limit(limit).all()
    for row in rows:
        _audit(db, user, row, request, "view", "laboratory_order")
    db.commit()
    return [_serialize(x, db) for x in rows]


@router.post("/orders/{order_id}/collect", dependencies=[Depends(require_permission("laboratory", "write", *WRITE))])
def collect_specimen(order_id: int, payload: LabSpecimenCollect, request: Request,
                     db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    if row.status not in {"requested", "collection_pending"}:
        raise HTTPException(409, "Specimen collection is not allowed in the current state")
    test = db.query(LabTest).filter(LabTest.id == row.test_id, LabTest.tenant_id == row.tenant_id).first()
    if not test:
        raise HTTPException(409, "Laboratory test configuration is missing")
    if db.query(LabSpecimen.id).filter(LabSpecimen.tenant_id == row.tenant_id, LabSpecimen.barcode == payload.barcode.strip()).first():
        raise HTTPException(409, "Specimen barcode already exists in this clinic")
    collected_at = _aware(payload.collected_at)
    specimen = LabSpecimen(tenant_id=row.tenant_id, order_id=row.id, barcode=payload.barcode.strip(),
                           specimen_type=test.specimen_type, status="collected",
                           collected_at=collected_at, collected_by_id=user.id)
    db.add(specimen)
    row.status = "collected"
    if row.clinical_order_id:
        linked = db.get(ClinicalOrder, row.clinical_order_id)
        if linked and linked.tenant_id == row.tenant_id:
            linked.status = "in_progress"
    _event(db, row, user, "specimen_collected", "Specimen collected and barcode assigned", collected_at)
    _audit(db, user, row, request, "update", "laboratory_specimen")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/orders/{order_id}/receive", dependencies=[Depends(require_permission("laboratory", "write", *WRITE))])
def receive_specimen(order_id: int, payload: LabSpecimenReceive, request: Request,
                     db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    specimen = db.query(LabSpecimen).filter(
        LabSpecimen.order_id == row.id, LabSpecimen.tenant_id == row.tenant_id
    ).with_for_update().first()
    if not specimen or specimen.status != "collected":
        raise HTTPException(409, "Only a collected specimen can be received")
    received_at = _aware(payload.received_at)
    if specimen.collected_at and received_at < _db_utc(specimen.collected_at):
        raise HTTPException(422, "Receipt cannot predate specimen collection")
    if payload.rejected:
        specimen.status, specimen.rejection_reason = "rejected", payload.rejection_reason.strip()
        row.status = "rejected"
        if row.clinical_order_id:
            linked = db.get(ClinicalOrder, row.clinical_order_id)
            if linked and linked.tenant_id == row.tenant_id:
                linked.status = "cancelled"
        event_type, description = "specimen_rejected", "Specimen rejected: " + specimen.rejection_reason
    else:
        specimen.status, specimen.received_at, specimen.received_by_id = "received", received_at, user.id
        row.status = "processing"
        event_type, description = "specimen_received", "Specimen received by laboratory"
    _event(db, row, user, event_type, description, received_at)
    _audit(db, user, row, request, "update", "laboratory_specimen")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/orders/{order_id}/results", status_code=201, dependencies=[Depends(require_permission("laboratory", "write", *WRITE))])
def enter_result(order_id: int, payload: LabResultCreate, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    specimen = db.query(LabSpecimen).filter(
        LabSpecimen.order_id == row.id, LabSpecimen.tenant_id == row.tenant_id
    ).first()
    if not specimen or specimen.status != "received" or row.status not in {"received", "processing", "result_pending"}:
        raise HTTPException(409, "A received specimen is required before result entry")
    existing = db.query(LabResult.id).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id,
        LabResult.status == "verified",
    ).first()
    pending = db.query(LabResult.id).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id,
        LabResult.status == "draft",
    ).first()
    if existing:
        raise HTTPException(409, "A verified result can only be changed through an amendment")
    if pending:
        raise HTTPException(409, "A draft result is already awaiting verification")
    test = db.query(LabTest).filter(LabTest.id == row.test_id, LabTest.tenant_id == row.tenant_id).first()
    result = LabResult(
        tenant_id=row.tenant_id, order_id=row.id, specimen_id=specimen.id,
        value_text=payload.value_text.strip() if payload.value_text else None,
        numeric_value=payload.numeric_value, unit=payload.unit or (test.unit if test else None),
        reference_range=payload.reference_range or (test.reference_range if test else None),
        abnormal_flag=payload.abnormal_flag, critical_flag=1 if payload.critical_flag else 0,
        interpretation=payload.interpretation, status="draft", entered_by_id=user.id,
    )
    db.add(result)
    row.status = "result_pending"
    _event(db, row, user, "result_entered", "Laboratory result entered and awaiting verification")
    if payload.critical_flag:
        _event(db, row, user, "critical_result_flagged", "Critical result flagged for immediate human review")
    _audit(db, user, row, request, "create", "laboratory_result")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/orders/{order_id}/amendments", status_code=201, dependencies=[Depends(require_permission("laboratory", "write", *VERIFY))])
def amend_result(order_id: int, payload: LabResultAmendment, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    previous = db.query(LabResult).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id,
        LabResult.status == "verified",
    ).order_by(LabResult.created_at.desc(), LabResult.id.desc()).first()
    specimen = db.query(LabSpecimen).filter(
        LabSpecimen.order_id == row.id, LabSpecimen.tenant_id == row.tenant_id
    ).first()
    pending = db.query(LabResult.id).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id,
        LabResult.status == "draft",
    ).first()
    if not previous or not specimen or specimen.status != "received":
        raise HTTPException(409, "A verified result and received specimen are required for amendment")
    if pending:
        raise HTTPException(409, "An amendment is already awaiting verification")
    test = db.query(LabTest).filter(LabTest.id == row.test_id, LabTest.tenant_id == row.tenant_id).first()
    result = LabResult(
        tenant_id=row.tenant_id, order_id=row.id, specimen_id=specimen.id,
        value_text=payload.value_text.strip() if payload.value_text else None,
        numeric_value=payload.numeric_value, unit=payload.unit or (test.unit if test else None),
        reference_range=payload.reference_range or (test.reference_range if test else None),
        abnormal_flag=payload.abnormal_flag, critical_flag=1 if payload.critical_flag else 0,
        interpretation=payload.interpretation, status="draft", amendment_reason=payload.amendment_reason.strip(),
        amended_from_id=previous.id, entered_by_id=user.id,
    )
    db.add(result)
    row.status = "result_pending"
    if row.clinical_order_id:
        linked = db.get(ClinicalOrder, row.clinical_order_id)
        if linked and linked.tenant_id == row.tenant_id:
            linked.status = "in_progress"
    _event(db, row, user, "result_amendment_entered", "Amendment entered; prior verified result retained")
    if payload.critical_flag:
        _event(db, row, user, "critical_result_flagged", "Amended result flagged for immediate human review")
    _audit(db, user, row, request, "create", "laboratory_result_amendment")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/orders/{order_id}/verify", dependencies=[Depends(require_permission("laboratory", "write", *VERIFY))])
def verify_result(order_id: int, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    result = db.query(LabResult).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id,
        LabResult.status == "draft",
    ).order_by(LabResult.created_at.desc(), LabResult.id.desc()).with_for_update().first()
    if not result:
        raise HTTPException(409, "No unverified result is available")
    result.status, result.verified_by_id, result.verified_at = "verified", user.id, _now()
    row.status = "completed"
    if row.clinical_order_id:
        linked = db.get(ClinicalOrder, row.clinical_order_id)
        if linked and linked.tenant_id == row.tenant_id:
            linked.status = "completed"
            linked.result_summary = result.value_text or str(result.numeric_value)
    _event(db, row, user, "result_verified", "Result verified by authorized clinician")
    if result.critical_flag:
        _event(db, row, user, "critical_result_acknowledgement_required",
               "Critical result verified; responsible clinical team must acknowledge and act")
    _audit(db, user, row, request, "update", "laboratory_result_verification")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/orders/{order_id}/critical-acknowledgement",
             dependencies=[Depends(require_permission("laboratory", "write", *VERIFY))])
def acknowledge_critical_result(order_id: int, request: Request, db: Session = Depends(get_db),
                                user: User = Depends(get_current_active_user)):
    """Record that an authorized clinician acknowledged a verified critical result."""
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    result = db.query(LabResult).filter(
        LabResult.order_id == row.id, LabResult.tenant_id == row.tenant_id,
        LabResult.status == "verified", LabResult.critical_flag == 1,
    ).order_by(LabResult.created_at.desc(), LabResult.id.desc()).first()
    if not result:
        raise HTTPException(409, "No verified critical result is available for acknowledgement")
    already = db.query(LabEvent.id).filter(
        LabEvent.order_id == row.id, LabEvent.tenant_id == row.tenant_id,
        LabEvent.event_type == "critical_result_acknowledged",
        LabEvent.description == f"Critical result #{result.id} acknowledged by an authorized clinician",
    ).first()
    if already:
        raise HTTPException(409, "This critical result has already been acknowledged")
    _event(db, row, user, "critical_result_acknowledged",
           f"Critical result #{result.id} acknowledged by an authorized clinician")
    _audit(db, user, row, request, "update", "laboratory_critical_result_acknowledgement")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/orders/{order_id}/cancel", dependencies=[Depends(require_permission("laboratory", "write", *WRITE))])
def cancel_order(order_id: int, payload: LabOrderCancel, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _order(order_id, user, db, True)
    if row.status in {"completed", "rejected", "cancelled"}:
        raise HTTPException(409, "This laboratory order can no longer be cancelled")
    row.status = "cancelled"
    if row.clinical_order_id:
        linked = db.get(ClinicalOrder, row.clinical_order_id)
        if linked and linked.tenant_id == row.tenant_id:
            linked.status = "cancelled"
    _event(db, row, user, "order_cancelled", "Laboratory order cancelled: " + payload.reason.strip())
    _audit(db, user, row, request, "update", "laboratory_order_cancellation")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)
