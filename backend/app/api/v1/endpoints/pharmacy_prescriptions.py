"""Electronic pharmacy prescriptions, pharmacist review and FEFO dispensing.

Interaction checks use only tenant-maintained, source-attributed rules. They are
not a comprehensive drug-interaction database and never replace clinical review.
"""
import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from itertools import combinations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import Doctor, MedicalRecord, Patient, PharmacyProduct, User
from app.models.pharmacy_inventory import PharmacyBatch, PharmacyStockMovement, PharmacyWarehouse
from app.models.pharmacy_prescriptions import (
    PharmacyPrescription, PharmacyPrescriptionItem, PharmacyInteractionRule,
    PharmacyPrescriptionReview, PharmacyDispense, PharmacyDispenseLine,
)

router = APIRouter()
RX_READ = Depends(require_permission("pharmacy_prescriptions", "read", "admin", "doctor", "pharmacist"))
RX_WRITE = Depends(require_permission("pharmacy_prescriptions", "write", "admin", "doctor"))
REVIEW = Depends(require_permission("pharmacy_prescriptions", "write", "admin", "pharmacist"))
DISPENSE = Depends(require_permission("pharmacy_dispensing", "write", "admin", "pharmacist"))


def _tenant(user: User) -> int:
    if user.tenant_id is None:
        raise HTTPException(403, "An active clinic context is required")
    return user.tenant_id


def _audit(db, user, request, action, entity, entity_id, metadata=None):
    log_activity(db, user_id=user.id, action=action, entity=entity, entity_id=entity_id,
                 metadata=metadata or {}, request=request)


def _normal(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().casefold())


def _review_context_hash(patient, items, products, rules) -> str:
    context = {
        "allergies": _normal(patient.allergies if patient else ""),
        "products": sorted([
            {"product_id": item.product_id,
             "ingredient": _normal(products[item.product_id].active_ingredient
                                   or products[item.product_id].generic_name
                                   or products[item.product_id].name)}
            for item in items if item.product_id in products
        ], key=lambda row: row["product_id"]),
        "rules": sorted([
            {"pair": rule.ingredient_pair, "severity": rule.severity,
             "note": rule.clinical_note, "source": rule.source_reference}
            for rule in rules
        ], key=lambda row: row["pair"]),
    }
    encoded = json.dumps(context, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _rx_payload(rx: PharmacyPrescription, db: Session):
    items = db.query(PharmacyPrescriptionItem).filter_by(
        prescription_id=rx.id, tenant_id=rx.tenant_id
    ).order_by(PharmacyPrescriptionItem.id).all()
    latest_review = db.query(PharmacyPrescriptionReview).filter_by(
        prescription_id=rx.id, tenant_id=rx.tenant_id
    ).order_by(PharmacyPrescriptionReview.created_at.desc(), PharmacyPrescriptionReview.id.desc()).first()
    return {
        "id": rx.id, "prescription_number": rx.prescription_number, "tenant_id": rx.tenant_id,
        "patient_id": rx.patient_id, "medical_record_id": rx.medical_record_id,
        "prescriber_id": rx.prescriber_id, "status": rx.status, "issued_at": rx.issued_at,
        "valid_until": rx.valid_until, "notes": rx.notes,
        "latest_review": ({"id": latest_review.id, "status": latest_review.status,
            "findings": json.loads(latest_review.findings_json),
            "acknowledged_warnings": bool(latest_review.acknowledged_warnings),
            "override_note": latest_review.override_note} if latest_review else None),
        "items": [{
            "id": i.id, "product_id": i.product_id, "dosage": i.dosage, "route": i.route,
            "frequency": i.frequency, "duration_days": i.duration_days,
            "quantity_prescribed": str(i.quantity_prescribed),
            "quantity_dispensed": str(i.quantity_dispensed),
            "refills_allowed": i.refills_allowed, "refills_used": i.refills_used,
            "instructions": i.instructions,
        } for i in items],
    }


class PrescriptionItemIn(BaseModel):
    product_id: int
    dosage: str = Field(min_length=1, max_length=160)
    route: str | None = Field(default=None, max_length=80)
    frequency: str = Field(min_length=1, max_length=160)
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    quantity_prescribed: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    refills_allowed: int = Field(default=0, ge=0, le=12)
    instructions: str | None = None


class PrescriptionIn(BaseModel):
    prescription_number: str = Field(min_length=1, max_length=64)
    patient_id: int
    medical_record_id: int | None = None
    doctor_id: int | None = None
    valid_until: date | None = None
    notes: str | None = None
    items: list[PrescriptionItemIn] = Field(min_length=1, max_length=100)


class InteractionRuleIn(BaseModel):
    ingredient_a: str = Field(min_length=2, max_length=255)
    ingredient_b: str = Field(min_length=2, max_length=255)
    severity: str
    clinical_note: str = Field(min_length=5, max_length=4000)
    source_reference: str = Field(min_length=5, max_length=500)


class ReviewIn(BaseModel):
    acknowledge_warnings: bool = False
    override_note: str | None = Field(default=None, max_length=2000)


class DispenseItemIn(BaseModel):
    prescription_item_id: int
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class DispenseIn(BaseModel):
    warehouse_id: int
    items: list[DispenseItemIn] = Field(min_length=1, max_length=100)
    notes: str | None = None


@router.get("/prescriptions", dependencies=[RX_READ])
def list_prescriptions(request: Request, status: str | None = None, patient_id: int | None = None,
                       db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    q = db.query(PharmacyPrescription).filter(PharmacyPrescription.tenant_id == tenant_id)
    if status:
        q = q.filter(PharmacyPrescription.status == status)
    if patient_id is not None:
        q = q.filter(PharmacyPrescription.patient_id == patient_id)
    rows = q.order_by(PharmacyPrescription.created_at.desc()).limit(300).all()
    log_phi_batch(db, user_id=user.id, accesses=[
        {"tenant_id": tenant_id, "patient_id": rx.patient_id, "resource_id": rx.id} for rx in rows
    ], action="view", resource="pharmacy_prescription", request=request)
    return [_rx_payload(rx, db) for rx in rows]


@router.get("/prescriptions/{prescription_id}", dependencies=[RX_READ])
def get_prescription(prescription_id: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    rx = db.query(PharmacyPrescription).filter_by(
        id=prescription_id, tenant_id=_tenant(user)
    ).first()
    if not rx:
        raise HTTPException(404, "Prescription not found")
    log_phi(db, user_id=user.id, patient_id=rx.patient_id, action="view",
            resource="pharmacy_prescription", resource_id=rx.id, tenant_id=rx.tenant_id, request=request)
    return _rx_payload(rx, db)


@router.post("/prescriptions", status_code=201, dependencies=[RX_WRITE])
def create_prescription(payload: PrescriptionIn, request: Request,
                        db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    patient = db.query(Patient).filter(
        Patient.id == payload.patient_id, Patient.tenant_id == tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if (not patient or not patient.user or patient.user.deleted_at is not None
            or patient.user.tenant_id != tenant_id):
        raise HTTPException(404, "Patient not found")
    if user.role == "doctor":
        doctor = db.query(Doctor).filter_by(user_id=user.id, tenant_id=tenant_id).first()
    else:
        doctor = db.query(Doctor).filter_by(id=payload.doctor_id, tenant_id=tenant_id).first() if payload.doctor_id else None
    if not doctor:
        raise HTTPException(403, "A prescriber profile in this clinic is required")
    if payload.valid_until and payload.valid_until < date.today():
        raise HTTPException(422, "Prescription validity date cannot be in the past")
    if payload.medical_record_id is not None:
        record = db.query(MedicalRecord).filter_by(
            id=payload.medical_record_id, patient_id=patient.id, doctor_id=doctor.id
        ).first()
        if not record:
            raise HTTPException(404, "Matching medical record not found")
    product_ids = {line.product_id for line in payload.items}
    products = db.query(PharmacyProduct).filter(
        PharmacyProduct.tenant_id == tenant_id,
        PharmacyProduct.id.in_(product_ids),
        PharmacyProduct.is_active.is_(True),
        PharmacyProduct.product_kind == "medication",
    ).all()
    if len(products) != len(product_ids):
        raise HTTPException(404, "One or more active medication products were not found")
    rx = PharmacyPrescription(
        tenant_id=tenant_id, prescription_number=payload.prescription_number.strip(),
        patient_id=patient.id, medical_record_id=payload.medical_record_id,
        prescriber_id=doctor.id, valid_until=payload.valid_until, notes=payload.notes,
        created_by=user.id, status="issued",
    )
    db.add(rx)
    db.flush()
    for line in payload.items:
        db.add(PharmacyPrescriptionItem(
            tenant_id=tenant_id, prescription_id=rx.id, product_id=line.product_id,
            dosage=line.dosage.strip(), route=line.route, frequency=line.frequency.strip(),
            duration_days=line.duration_days, quantity_prescribed=line.quantity_prescribed,
            refills_allowed=line.refills_allowed, instructions=line.instructions,
        ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Prescription number already exists in this clinic")
    db.refresh(rx)
    log_phi(db, user_id=user.id, patient_id=rx.patient_id, action="edit",
            resource="pharmacy_prescription", resource_id=rx.id, tenant_id=tenant_id, request=request)
    _audit(db, user, request, "pharmacy.prescription.issue", "pharmacy_prescription", rx.id)
    return _rx_payload(rx, db)


@router.get("/interaction-rules", dependencies=[RX_READ])
def list_interaction_rules(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    return db.query(PharmacyInteractionRule).filter_by(
        tenant_id=_tenant(user), is_active=1
    ).order_by(PharmacyInteractionRule.ingredient_a, PharmacyInteractionRule.ingredient_b).all()


@router.post("/interaction-rules", status_code=201,
             dependencies=[Depends(require_permission("pharmacy_prescriptions", "write", "admin"))])
def create_interaction_rule(payload: InteractionRuleIn, request: Request,
                            db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    if user.role != "admin":
        raise HTTPException(403, "Only clinic administrators can maintain interaction rules")
    severity = payload.severity.strip().lower()
    if severity not in {"low", "moderate", "high", "contraindicated"}:
        raise HTTPException(422, "Unsupported interaction severity")
    a, b = sorted([_normal(payload.ingredient_a), _normal(payload.ingredient_b)])
    if a == b:
        raise HTTPException(422, "Interaction must reference two different active ingredients")
    obj = PharmacyInteractionRule(
        tenant_id=_tenant(user), ingredient_pair=f"{a}|{b}",
        ingredient_a=payload.ingredient_a.strip(), ingredient_b=payload.ingredient_b.strip(),
        severity=severity, clinical_note=payload.clinical_note.strip(),
        source_reference=payload.source_reference.strip(), created_by=user.id,
    )
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This interaction rule already exists")
    db.refresh(obj)
    _audit(db, user, request, "pharmacy.interaction_rule.create", "pharmacy_interaction_rule", obj.id)
    return obj


@router.post("/prescriptions/{prescription_id}/review", dependencies=[REVIEW])
def review_prescription(prescription_id: int, payload: ReviewIn, request: Request,
                        db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    rx = db.query(PharmacyPrescription).filter_by(
        id=prescription_id, tenant_id=tenant_id
    ).with_for_update().first()
    if not rx or rx.status not in {"issued", "partially_dispensed"}:
        raise HTTPException(404, "Active prescription not found")
    patient = db.query(Patient).filter_by(id=rx.patient_id, tenant_id=tenant_id).first()
    items = db.query(PharmacyPrescriptionItem).filter_by(
        prescription_id=rx.id, tenant_id=tenant_id
    ).all()
    products = {p.id: p for p in db.query(PharmacyProduct).filter(
        PharmacyProduct.tenant_id == tenant_id,
        PharmacyProduct.id.in_([i.product_id for i in items]),
    ).all()}
    allergies_text = _normal(patient.allergies if patient else "")
    allergy_tokens = [x.strip() for x in re.split(r"[,;\n|]+", allergies_text) if x.strip()]
    findings = []
    ingredients = []
    for item in items:
        product = products.get(item.product_id)
        if not product:
            continue
        ingredient = product.active_ingredient or product.generic_name or product.name
        normalized = _normal(ingredient)
        ingredients.append((item, product, normalized))
        if any(token == normalized or token in normalized or normalized in token for token in allergy_tokens):
            findings.append({"type": "possible_allergy_match", "severity": "contraindicated",
                "product_id": product.id, "ingredient": ingredient,
                "detail": "Possible match against the patient's recorded allergy text; prescriber confirmation is required."})
    rules = db.query(PharmacyInteractionRule).filter_by(tenant_id=tenant_id, is_active=1).all()
    review_context_hash = _review_context_hash(patient, items, products, rules)
    rule_map = {r.ingredient_pair: r for r in rules}
    for (_left, lp, li), (_right, rp, ri) in combinations(ingredients, 2):
        rule = rule_map.get("|".join(sorted([li, ri])))
        if rule:
            findings.append({"type": "configured_interaction", "severity": rule.severity,
                "product_ids": [lp.id, rp.id], "ingredients": [rule.ingredient_a, rule.ingredient_b],
                "detail": rule.clinical_note, "source_reference": rule.source_reference})
    hard = any(f["severity"] in {"high", "contraindicated"} for f in findings)
    warnings = bool(findings)
    if hard:
        review_status = "blocked"
    elif warnings and not payload.acknowledge_warnings:
        review_status = "needs_acknowledgement"
    elif warnings:
        if not payload.override_note or len(payload.override_note.strip()) < 8:
            raise HTTPException(422, "A pharmacist note is required to acknowledge warnings")
        review_status = "reviewed_with_warnings"
    else:
        review_status = "cleared"
    review = PharmacyPrescriptionReview(
        tenant_id=tenant_id, prescription_id=rx.id, reviewer_id=user.id,
        status=review_status, findings_json=json.dumps(findings, ensure_ascii=False),
        review_context_hash=review_context_hash,
        acknowledged_warnings=int(bool(warnings and payload.acknowledge_warnings and not hard)),
        override_note=payload.override_note.strip() if payload.override_note else None,
    )
    db.add(review)
    db.commit()
    log_phi(db, user_id=user.id, patient_id=rx.patient_id, action="edit",
            resource="pharmacy_prescription_review", resource_id=review.id,
            tenant_id=tenant_id, request=request)
    _audit(db, user, request, "pharmacy.prescription.review", "pharmacy_prescription", rx.id,
           {"review_status": review_status, "finding_count": len(findings)})
    return {"id": review.id, "prescription_id": rx.id, "status": review_status,
            "findings": findings, "acknowledged_warnings": bool(review.acknowledged_warnings),
            "reviewed_at": review.created_at}


@router.get("/prescriptions/{prescription_id}/reviews", dependencies=[REVIEW])
def list_prescription_reviews(prescription_id: int, request: Request, db: Session = Depends(get_db),
                              user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    rx = db.query(PharmacyPrescription).filter_by(id=prescription_id, tenant_id=tenant_id).first()
    if not rx:
        raise HTTPException(404, "Prescription not found")
    rows = db.query(PharmacyPrescriptionReview).filter_by(
        prescription_id=prescription_id, tenant_id=tenant_id
    ).order_by(PharmacyPrescriptionReview.created_at.desc()).all()
    log_phi(db, user_id=user.id, patient_id=rx.patient_id, action="view",
            resource="pharmacy_prescription_reviews", resource_id=prescription_id,
            tenant_id=tenant_id, request=request)
    return [{"id": r.id, "status": r.status, "findings": json.loads(r.findings_json),
             "acknowledged_warnings": bool(r.acknowledged_warnings),
             "override_note": r.override_note, "reviewer_id": r.reviewer_id,
             "created_at": r.created_at} for r in rows]


@router.get("/dispenses", dependencies=[RX_READ])
def list_dispenses(request: Request, prescription_id: int | None = None,
                   db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    query = db.query(PharmacyDispense).filter(PharmacyDispense.tenant_id == tenant_id)
    if prescription_id is not None:
        query = query.filter(PharmacyDispense.prescription_id == prescription_id)
    rows = query.order_by(PharmacyDispense.dispensed_at.desc()).limit(300).all()
    accesses = []
    result = []
    for dispense in rows:
        rx = db.query(PharmacyPrescription).filter_by(
            id=dispense.prescription_id, tenant_id=tenant_id
        ).first()
        if not rx:
            continue
        accesses.append({"tenant_id": tenant_id, "patient_id": rx.patient_id, "resource_id": dispense.id})
        lines = db.query(PharmacyDispenseLine).join(
            PharmacyBatch, PharmacyDispenseLine.batch_id == PharmacyBatch.id
        ).filter(
            PharmacyDispenseLine.dispense_id == dispense.id,
            PharmacyDispenseLine.tenant_id == tenant_id,
        ).order_by(PharmacyBatch.expires_on.asc(), PharmacyDispenseLine.id.asc()).all()
        batch_ids = [line.batch_id for line in lines]
        batches = {b.id: b for b in db.query(PharmacyBatch).filter(
            PharmacyBatch.tenant_id == tenant_id, PharmacyBatch.id.in_(batch_ids)
        ).all()} if batch_ids else {}
        result.append({
            "id": dispense.id, "prescription_id": rx.id,
            "prescription_number": rx.prescription_number, "patient_id": rx.patient_id,
            "warehouse_id": dispense.warehouse_id, "dispensed_by": dispense.dispensed_by,
            "status": dispense.status, "dispensed_at": dispense.dispensed_at,
            "notes": dispense.notes,
            "lines": [{"prescription_item_id": line.prescription_item_id,
                       "batch_id": line.batch_id,
                       "batch_number": batches[line.batch_id].batch_number if line.batch_id in batches else None,
                       "quantity": str(line.quantity)} for line in lines],
        })
    log_phi_batch(db, user_id=user.id, accesses=accesses, action="view",
                  resource="pharmacy_dispense_history", request=request)
    return result


@router.post("/dispenses", status_code=201, dependencies=[DISPENSE])
def dispense_prescription(payload: DispenseIn, request: Request,
                          db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    tenant_id = _tenant(user)
    item_ids = [line.prescription_item_id for line in payload.items]
    if len(item_ids) != len(set(item_ids)):
        raise HTTPException(422, "Duplicate prescription item lines are not allowed")
    items = {i.id: i for i in db.query(PharmacyPrescriptionItem).filter(
        PharmacyPrescriptionItem.id.in_(item_ids), PharmacyPrescriptionItem.tenant_id == tenant_id
    ).with_for_update().all()}
    if len(items) != len(item_ids):
        raise HTTPException(404, "Prescription item not found")
    prescription_ids = {i.prescription_id for i in items.values()}
    if len(prescription_ids) != 1:
        raise HTTPException(422, "A dispense operation can only contain one prescription")
    rx = db.query(PharmacyPrescription).filter_by(
        id=next(iter(prescription_ids)), tenant_id=tenant_id
    ).with_for_update().first()
    if not rx or rx.status not in {"issued", "partially_dispensed"}:
        raise HTTPException(404, "Active prescription not found")
    if rx.valid_until and rx.valid_until < date.today():
        raise HTTPException(409, "Prescription has expired")
    latest_review = db.query(PharmacyPrescriptionReview).filter_by(
        prescription_id=rx.id, tenant_id=tenant_id
    ).order_by(PharmacyPrescriptionReview.created_at.desc(), PharmacyPrescriptionReview.id.desc()).first()
    if not latest_review or latest_review.status not in {"cleared", "reviewed_with_warnings"}:
        raise HTTPException(409, "A completed pharmacist review is required before dispensing")
    patient = db.query(Patient).filter_by(id=rx.patient_id, tenant_id=tenant_id).first()
    all_rx_items = db.query(PharmacyPrescriptionItem).filter_by(
        prescription_id=rx.id, tenant_id=tenant_id
    ).all()
    current_products = {p.id: p for p in db.query(PharmacyProduct).filter(
        PharmacyProduct.tenant_id == tenant_id,
        PharmacyProduct.id.in_([line.product_id for line in all_rx_items]),
    ).all()}
    current_rules = db.query(PharmacyInteractionRule).filter_by(
        tenant_id=tenant_id, is_active=1
    ).all()
    if latest_review.review_context_hash != _review_context_hash(
        patient, all_rx_items, current_products, current_rules
    ):
        raise HTTPException(409, "Patient allergy, medication catalogue or interaction rules changed; pharmacist review is required again")
    warehouse = db.query(PharmacyWarehouse).filter_by(
        id=payload.warehouse_id, tenant_id=tenant_id, is_active=1
    ).first()
    if not warehouse:
        raise HTTPException(404, "Warehouse not found")
    dispense = PharmacyDispense(tenant_id=tenant_id, prescription_id=rx.id,
        warehouse_id=warehouse.id, dispensed_by=user.id, notes=payload.notes)
    db.add(dispense)
    db.flush()
    for requested in payload.items:
        item = items[requested.prescription_item_id]
        max_total = Decimal(item.quantity_prescribed) * (item.refills_allowed + 1)
        remaining = max_total - Decimal(item.quantity_dispensed)
        if requested.quantity > remaining:
            db.rollback()
            raise HTTPException(409, "Requested quantity exceeds the remaining prescription allowance")
        batches = db.query(PharmacyBatch).filter(
            PharmacyBatch.tenant_id == tenant_id,
            PharmacyBatch.product_id == item.product_id,
            PharmacyBatch.warehouse_id == warehouse.id,
            PharmacyBatch.quantity > 0,
            PharmacyBatch.expires_on >= date.today(),
        ).order_by(PharmacyBatch.expires_on.asc(), PharmacyBatch.id.asc()).with_for_update().all()
        available = sum((Decimal(b.quantity) for b in batches), Decimal("0"))
        if available < requested.quantity:
            db.rollback()
            raise HTTPException(409, "Insufficient unexpired stock for one or more products")
        remaining_to_allocate = requested.quantity
        for batch in batches:
            if remaining_to_allocate <= 0:
                break
            allocated = min(Decimal(batch.quantity), remaining_to_allocate)
            batch.quantity = Decimal(batch.quantity) - allocated
            db.add(PharmacyDispenseLine(
                tenant_id=tenant_id, dispense_id=dispense.id,
                prescription_item_id=item.id, batch_id=batch.id, quantity=allocated,
            ))
            db.add(PharmacyStockMovement(
                tenant_id=tenant_id, product_id=item.product_id, batch_id=batch.id,
                warehouse_id=warehouse.id, quantity_delta=-allocated, movement_type="dispense",
                reference_type="pharmacy_dispense", reference_id=dispense.id,
                reason="Prescription dispensing", user_id=user.id,
            ))
            remaining_to_allocate -= allocated
        item.quantity_dispensed = Decimal(item.quantity_dispensed) + requested.quantity
        item.refills_used = min(item.refills_allowed, int(item.quantity_dispensed // Decimal(item.quantity_prescribed)))
    all_items = db.query(PharmacyPrescriptionItem).filter_by(
        prescription_id=rx.id, tenant_id=tenant_id
    ).all()
    rx.status = "dispensed" if all(
        Decimal(i.quantity_dispensed) >= Decimal(i.quantity_prescribed) * (i.refills_allowed + 1)
        for i in all_items
    ) else "partially_dispensed"
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409, "Dispensing could not be committed; inventory was not changed")
    db.refresh(dispense)
    log_phi(db, user_id=user.id, patient_id=rx.patient_id, action="edit",
            resource="pharmacy_dispense", resource_id=dispense.id,
            tenant_id=tenant_id, request=request)
    _audit(db, user, request, "pharmacy.prescription.dispense", "pharmacy_dispense", dispense.id,
           {"prescription_id": rx.id, "line_count": len(payload.items)})
    lines = db.query(PharmacyDispenseLine).filter_by(dispense_id=dispense.id).all()
    return {"id": dispense.id, "prescription_id": rx.id, "status": dispense.status,
            "dispensed_at": dispense.dispensed_at, "prescription_status": rx.status,
            "lines": [{"prescription_item_id": line.prescription_item_id, "batch_id": line.batch_id,
                       "quantity": str(line.quantity)} for line in lines]}
