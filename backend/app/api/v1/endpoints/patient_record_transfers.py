"""Patient-controlled, source-network-approved cross-network record exchange."""
import hashlib
import hmac
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.config.settings import settings
from app.core.phi_audit import log_phi_batch
from app.core.tenant_guard import block_superadmin_phi
from app.core.permissions import Role, STAFF_ROLES
from app.database.database import get_db
from app.services.storage_service import read_stored_file
from app.models import (
    Appointment, ClinicalEncounter, ClinicalOrder, Doctor, EmergencyVisit, ImagingReport, ImagingStudy,
    InpatientAdmission, LabOrder, LabResult, MedicalRecord, Patient, PatientClinicMembership,
    PatientDocument, PathologyCase, PathologyReport, PatientRecordTransferItem,
    PatientRecordTransferRequest, PatientTransferredRecord, PHIAccessLog, SurgicalCase, Tenant,
    TenantNetwork, TenantNetworkAdmin, User,
)
router = APIRouter()
EXPIRY_DAYS = 14
# Explicit export contract: never serialize arbitrary ORM columns.
TRANSFER_FIELDS = {
 "medical_record": {"chief_complaint","diagnosis","icd10_code","icd11_code","systolic_bp_mm_hg","diastolic_bp_mm_hg","heart_rate_bpm","respiratory_rate_min","temperature_celsius","oxygen_saturation_pct","weight_kg","height_cm","treatment_plan","notes","created_at"},
 "clinical_encounter": {"encounter_type","status","started_at","ended_at","chief_complaint","clinical_summary","assessment","treatment_plan","history_present_illness","medical_history","surgical_history","family_history","medication_history","physical_exam","patient_instructions","follow_up_plan","created_at"},
 "clinical_order": {"order_type","status","priority","code","description","instructions","due_at","result_summary","created_at"},
 "emergency_visit": {"status","acuity","chief_complaint","triage_notes","arrival_at","started_at","disposition","disposition_notes","closed_at","created_at"},
 "surgical_case": {"status","procedure_name","diagnosis","urgency","scheduled_at","estimated_duration_minutes","preoperative_assessment","asa_class","fasting_confirmed","allergies_reviewed","consent_confirmed_at","anesthesia_type","anesthesia_notes","planned_start_at","incision_at","closure_at","ended_at","operative_findings","operative_report","complications","created_at"},
 "inpatient_admission": {"status","priority","admitted_at","discharged_at","admission_reason","discharge_summary","discharge_condition","discharge_instructions","created_at"},
 "lab_order": {"status","priority","instructions","created_at"},
 "imaging_study": {"status","study_name","body_site","laterality","priority","instructions","scheduled_at","performed_at","estimated_duration_minutes","created_at"},
 "pathology_case": {"status","case_type","priority","clinical_history","received_at","created_at"},
 "patient_document": {"title","description","document_date","created_at","file_name","file_size","mime_type"},
 "lab_result": {"value_text","numeric_value","unit","reference_range","abnormal_flag","critical_flag","interpretation","status","verified_at","created_at"},
 "imaging_report": {"findings","impression","recommendations","status","signed_at","created_at"},
 "pathology_report": {"macroscopic_description","microscopic_description","diagnosis","comment","status","signed_at","created_at"},
}

class TransferRequestIn(BaseModel):
    destination_tenant_id: int
    reason: str | None = Field(default=None, max_length=1000)
    consent_confirmed: bool
    idempotency_key: str = Field(min_length=12, max_length=80)

class TransferDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject|clarification)$")
    selections: list[dict] = Field(default_factory=list, max_length=250)
    message: str | None = Field(default=None, max_length=1000)

class NetworkAdminGrantIn(BaseModel):
    user_id: int
    network_id: int | None = None
    tenant_id: int | None = None

DIRECT = {
    "medical_record": MedicalRecord, "clinical_encounter": ClinicalEncounter,
    "clinical_order": ClinicalOrder, "emergency_visit": EmergencyVisit,
    "surgical_case": SurgicalCase, "inpatient_admission": InpatientAdmission,
    "lab_order": LabOrder, "imaging_study": ImagingStudy,
    "pathology_case": PathologyCase, "patient_document": PatientDocument,
}
NESTED = {
    "lab_result": (LabResult, LabOrder, "order_id"),
    "imaging_report": (ImagingReport, ImagingStudy, "study_id"),
    "pathology_report": (PathologyReport, PathologyCase, "case_id"),
}

def _patient(db, user):
    if user.role != Role.PATIENT:
        raise HTTPException(403, "Patient account required")
    p = db.query(Patient).filter(Patient.user_id == user.id, Patient.deleted_at.is_(None)).first()
    if not p:
        raise HTTPException(404, "Patient identity not found")
    return p

def _scope(t):
    return ("network", t.network_id) if t.network_id is not None else ("tenant", t.id)

def _same_network(a, b):
    return _scope(a) == _scope(b)

def _is_admin(db, user, tenant):
    # Even platform superadmins need an explicit source-scope grant before
    # viewing transfer candidates, which contain protected health information.
    q = db.query(TenantNetworkAdmin).filter_by(user_id=user.id, is_active=True)
    scopes = [TenantNetworkAdmin.tenant_id == tenant.id]
    if tenant.network_id is not None:
        scopes.append(TenantNetworkAdmin.network_id == tenant.network_id)
    return q.filter(or_(*scopes)).first() is not None

def _origin_request(db, request_id, user):
    row = db.query(PatientRecordTransferRequest).filter_by(id=request_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Transfer request not found")
    source = db.get(Tenant, row.source_tenant_id)
    if not source or not _is_admin(db, user, source):
        raise HTTPException(403, "Source network administrator required")
    return row

def _json(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


def _as_utc(value):
    """Normalize database datetimes (including SQLite naive values) to UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _snapshot(record, kind=None):
    kind = kind or next((k for k, model in DIRECT.items() if isinstance(record, model)), None)
    if kind is None:
        kind = next((k for k, (model, _, _) in NESTED.items() if isinstance(record, model)), None)
    allowed = TRANSFER_FIELDS.get(kind, set())
    return {name: _json(getattr(record, name)) for name in sorted(allowed)
            if hasattr(record, name) and getattr(record, name) is not None}

def _snapshot_payload(record, kind):
    payload = _snapshot(record, kind)
    # Bind the reviewed patient-document metadata to the exact binary bytes.
    # Never expose a storage path or bucket key in the transfer payload.
    if kind == "patient_document" and hasattr(record, "file_data") and hasattr(record, "file_path"):
        try:
            binary = bytes(record.file_data) if record.file_data is not None else read_stored_file(record.file_path)
        except (FileNotFoundError, PermissionError, ValueError) as exc:
            raise HTTPException(409, "The source attachment is unavailable for review") from exc
        except (OSError, RuntimeError) as exc:
            raise HTTPException(503, "Private source attachment storage is temporarily unavailable") from exc
        if not binary:
            raise HTTPException(409, "The source attachment is empty and cannot be transferred")
        if len(binary) > settings.MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, "The source attachment exceeds the configured transfer limit")
        payload["attachment_sha256"] = hashlib.sha256(binary).hexdigest()
        payload["attachment_size"] = len(binary)
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return payload, serialized, hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _has_imported_items(db, row):
    return db.query(PatientTransferredRecord.id).filter_by(request_id=row.id).first() is not None


def _destination_import_keys(db, destination_tenant_id, source_tenant_id, patient_id):
    rows = db.query(PatientTransferredRecord.source_resource_type,
                    PatientTransferredRecord.source_record_id).filter_by(
        destination_tenant_id=destination_tenant_id, source_tenant_id=source_tenant_id,
        patient_id=patient_id
    ).all()
    return {(kind, record_id) for kind, record_id in rows}

def _next_transfer_status(candidate_keys, imported_keys):
    return "transferred" if candidate_keys and candidate_keys.issubset(imported_keys) else "approved_partially"

def _decision_allowed(row, decision, has_imports):
    if row.status not in {"submitted", "under_review", "needs_clarification", "approved_partially"}:
        return False
    return not has_imports or decision == "approve"

def _find_record(db, kind, rid, patient, source):
    if kind in DIRECT:
        model = DIRECT[kind]
        if not hasattr(model, "patient_id"):
            raise HTTPException(422, "Unsupported resource ownership mapping")
        q = db.query(model).filter(model.id == rid, model.patient_id == patient.id)
        if hasattr(model, "tenant_id"):
            q = q.filter(model.tenant_id == source.id)
        elif model is MedicalRecord and patient.tenant_id != source.id:
            return None
        return q.first()
    if kind in NESTED:
        model, parent, fk = NESTED[kind]
        if not hasattr(parent, "patient_id"):
            raise HTTPException(422, "Unsupported parent ownership mapping")
        return db.query(model).join(parent, getattr(model, fk) == parent.id).filter(
            model.id == rid, parent.patient_id == patient.id, parent.tenant_id == source.id
        ).first()
    raise HTTPException(422, "Unsupported resource type")

def _available_page(db, patient, source, destination, offset, limit):
    """Fetch a stable, globally paginated candidate page without loading all PHI."""
    definitions = []
    for kind, model in DIRECT.items():
        if not hasattr(model, "patient_id"):
            continue
        if model is MedicalRecord and patient.tenant_id != source.id:
            continue
        query = db.query(model).filter(model.patient_id == patient.id)
        if hasattr(model, "tenant_id"):
            query = query.filter(model.tenant_id == source.id)
        already_imported = db.query(PatientTransferredRecord.id).filter(
            PatientTransferredRecord.destination_tenant_id == destination.id,
            PatientTransferredRecord.source_tenant_id == source.id,
            PatientTransferredRecord.patient_id == patient.id,
            PatientTransferredRecord.source_resource_type == kind,
            PatientTransferredRecord.source_record_id == cast(model.id, String),
        ).exists()
        query = query.filter(~already_imported)
        definitions.append((kind, model, query, query.count(), False))
    for kind, (model, parent, fk) in NESTED.items():
        query = db.query(model).join(parent, getattr(model, fk) == parent.id).filter(
            parent.patient_id == patient.id, parent.tenant_id == source.id)
        already_imported = db.query(PatientTransferredRecord.id).filter(
            PatientTransferredRecord.destination_tenant_id == destination.id,
            PatientTransferredRecord.source_tenant_id == source.id,
            PatientTransferredRecord.patient_id == patient.id,
            PatientTransferredRecord.source_resource_type == kind,
            PatientTransferredRecord.source_record_id == cast(model.id, String),
        ).exists()
        query = query.filter(~already_imported)
        definitions.append((kind, model, query, query.count(), True))
    total = sum(item[3] for item in definitions)
    remaining_skip = offset
    remaining_take = limit
    items = []
    for kind, model, query, count, nested in definitions:
        if remaining_take <= 0:
            break
        if remaining_skip >= count:
            remaining_skip -= count
            continue
        local_offset = remaining_skip
        remaining_skip = 0
        records = query.order_by(model.id.desc()).offset(local_offset).limit(remaining_take).all()
        for rec in records:
            data, _, digest = _snapshot_payload(rec, kind)
            summary = (data.get("title") or data.get("study_name") or data.get("procedure_name")
                       or data.get("diagnosis") or data.get("impression") or data.get("interpretation")
                       or data.get("value_text") or data.get("chief_complaint") or data.get("encounter_type") or kind)
            items.append({"resource_type": kind, "record_id": str(rec.id), "summary": str(summary)[:180],
                          "recorded_at": data.get("created_at") or data.get("started_at") or data.get("admitted_at"),
                          "preview": data, "preview_checksum": digest})
        remaining_take -= len(records)
    return items, total


def _candidate_keys(db, patient, source):
    keys = set()
    for kind, model in DIRECT.items():
        if not hasattr(model, "patient_id") or (model is MedicalRecord and patient.tenant_id != source.id):
            continue
        query = db.query(model.id).filter(model.patient_id == patient.id)
        if hasattr(model, "tenant_id"):
            query = query.filter(model.tenant_id == source.id)
        keys.update((kind, str(record_id)) for (record_id,) in query.all())
    for kind, (model, parent, fk) in NESTED.items():
        query = db.query(model.id).join(parent, getattr(model, fk) == parent.id).filter(
            parent.patient_id == patient.id, parent.tenant_id == source.id)
        keys.update((kind, str(record_id)) for (record_id,) in query.all())
    return keys


@router.post("/requests", status_code=201)
def create_request(payload: TransferRequestIn, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    patient = _patient(db, me)
    if not payload.consent_confirmed:
        raise HTTPException(400, "Explicit patient consent is required")
    source_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    source, dest = db.get(Tenant, source_id), db.get(Tenant, payload.destination_tenant_id)
    if not source or source.status != "active" or not dest or dest.status != "active":
        raise HTTPException(404, "Source or destination clinic not found")
    membership = db.query(PatientClinicMembership).filter_by(patient_id=patient.id, tenant_id=source.id, status="active").first()
    if not membership:
        raise HTTPException(403, "Active source clinic membership required")
    if _same_network(source, dest):
        raise HTTPException(409, "No cross-network transfer is needed within the same network")
    destination_membership = db.query(PatientClinicMembership).filter_by(
        patient_id=patient.id, tenant_id=dest.id, status="active"
    ).first()
    if not destination_membership:
        raise HTTPException(403, "Join the destination clinic before requesting a record transfer")
    existing = db.query(PatientRecordTransferRequest).filter_by(patient_id=patient.id, idempotency_key=payload.idempotency_key).first()
    if existing:
        if existing.source_tenant_id != source.id or existing.destination_tenant_id != dest.id:
            raise HTTPException(409, "Idempotency key was already used for a different transfer")
        return {"id": existing.id, "status": existing.status, "expires_at": existing.expires_at.isoformat()}
    now = datetime.now(timezone.utc)
    row = PatientRecordTransferRequest(patient_id=patient.id, source_tenant_id=source.id, destination_tenant_id=dest.id,
        source_network_id=source.network_id, destination_network_id=dest.network_id, status="submitted",
        reason=payload.reason, patient_consent_at=now, expires_at=now + timedelta(days=EXPIRY_DAYS),
        idempotency_key=payload.idempotency_key)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.query(PatientRecordTransferRequest).filter_by(
            patient_id=patient.id, idempotency_key=payload.idempotency_key
        ).first()
        if not existing:
            raise
        if existing.source_tenant_id != source.id or existing.destination_tenant_id != dest.id:
            raise HTTPException(409, "Idempotency key was already used for a different transfer")
        return {"id": existing.id, "status": existing.status, "expires_at": existing.expires_at.isoformat()}
    log_activity(db, user_id=me.id, action="patient.record_transfer.submitted", entity="patient_record_transfer_request",
                 entity_id=row.id, metadata={"source_tenant_id": source.id, "destination_tenant_id": dest.id}, request=request)
    db.refresh(row)
    return {"id": row.id, "status": row.status, "expires_at": row.expires_at.isoformat()}


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: int, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    patient = _patient(db, me)
    row = db.query(PatientRecordTransferRequest).filter_by(
        id=request_id, patient_id=patient.id
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Transfer request not found")
    if row.status not in {"submitted", "under_review", "needs_clarification"} or _has_imported_items(db, row):
        raise HTTPException(409, "This request can no longer be cancelled")
    row.status = "cancelled"
    db.commit()
    log_activity(db, user_id=me.id, action="patient.record_transfer.cancelled",
                 entity="patient_record_transfer_request", entity_id=row.id, request=request)
    return {"id": row.id, "status": row.status}

@router.get("/requests/me")
def my_requests(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    p = _patient(db, me)
    rows = db.query(PatientRecordTransferRequest).filter_by(patient_id=p.id).order_by(PatientRecordTransferRequest.created_at.desc()).limit(100).all()
    return [{"id": r.id, "source_tenant_id": r.source_tenant_id, "destination_tenant_id": r.destination_tenant_id,
             "status": r.status, "reason": r.reason, "submitted_at": r.submitted_at.isoformat(),
             "expires_at": r.expires_at.isoformat(), "clarification_message": r.clarification_message} for r in rows]

@router.get("/origin/inbox")
def origin_inbox(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    scopes = db.query(TenantNetworkAdmin).filter_by(user_id=me.id, is_active=True).all()
    if not scopes:
        raise HTTPException(403, "Explicit source-network or source-clinic grant required")
    conditions = []
    networks = [scope.network_id for scope in scopes if scope.network_id is not None]
    tenants = [scope.tenant_id for scope in scopes if scope.tenant_id is not None]
    if networks:
        conditions.append(PatientRecordTransferRequest.source_network_id.in_(networks))
    if tenants:
        conditions.append(PatientRecordTransferRequest.source_tenant_id.in_(tenants))
    q = db.query(PatientRecordTransferRequest).filter(or_(*conditions))
    now = datetime.now(timezone.utc)
    rows = q.filter(
        PatientRecordTransferRequest.status.in_(["submitted", "under_review", "needs_clarification", "approved_partially"]),
        PatientRecordTransferRequest.expires_at > now,
    ).order_by(PatientRecordTransferRequest.submitted_at.asc()).limit(200).all()
    return [{"id": r.id, "patient_id": r.patient_id, "source_tenant_id": r.source_tenant_id,
             "destination_tenant_id": r.destination_tenant_id, "status": r.status,
             "submitted_at": r.submitted_at.isoformat(), "expires_at": r.expires_at.isoformat()} for r in rows]

@router.get("/origin/{request_id}/available-records")
def available_records(request_id: int, request: Request, offset: int = Query(0, ge=0),
                      limit: int = Query(100, ge=1, le=100),
                      db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    row = _origin_request(db, request_id, me)
    if row.status not in {"submitted", "under_review", "needs_clarification", "approved_partially"}:
        raise HTTPException(409, "Request is no longer reviewable")
    if _as_utc(row.expires_at) <= datetime.now(timezone.utc):
        row.status = "expired"; db.commit()
        raise HTTPException(410, "Request expired")
    if row.status != "approved_partially":
        row.status = "under_review"
    db.commit()
    source, destination = db.get(Tenant, row.source_tenant_id), db.get(Tenant, row.destination_tenant_id)
    patient = db.get(Patient, row.patient_id)
    page, total = _available_page(db, patient, source, destination, offset, limit)
    for kind in {item["resource_type"] for item in page}:
        log_phi_batch(db, user_id=me.id, action="read",
                      resource=f"transfer_candidate_{kind}",
                      accesses=[{"patient_id": row.patient_id, "tenant_id": source.id,
                                 "resource_id": int(item["record_id"])}
                                for item in page if item["resource_type"] == kind],
                      request=request)
    log_activity(db, user_id=me.id, action="patient.record_transfer.records_reviewed",
                 entity="patient_record_transfer_request", entity_id=row.id,
                 metadata={"candidate_count": len(page), "offset": offset, "total": total}, request=request)
    return {"items": page, "offset": offset, "limit": limit, "total": total,
            "has_more": offset + len(page) < total}

@router.post("/origin/{request_id}/decision")
def decide(request_id: int, payload: TransferDecisionIn, request: Request,
           db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    row = _origin_request(db, request_id, me)
    has_imports = _has_imported_items(db, row)
    if not _decision_allowed(row, payload.decision, has_imports):
        raise HTTPException(409, "Request state does not allow this decision")
    now = datetime.now(timezone.utc)
    if _as_utc(row.expires_at) <= now:
        row.status = "expired"; db.commit()
        raise HTTPException(410, "Request expired")
    if payload.decision == "clarification":
        if not payload.message:
            raise HTTPException(422, "Clarification message required")
        row.status = "needs_clarification"; row.clarification_message = payload.message
        row.reviewed_by_id = me.id; row.reviewed_at = now; db.commit()
        log_activity(db, user_id=me.id, action="patient.record_transfer.clarification_requested",
                     entity="patient_record_transfer_request", entity_id=row.id,
                     metadata={"message_length": len(payload.message)}, request=request)
        return {"id": row.id, "status": row.status}
    if payload.decision == "reject":
        row.status = "rejected"; row.reviewed_by_id = me.id; row.reviewed_at = now; db.commit()
        log_activity(db, user_id=me.id, action="patient.record_transfer.rejected",
                     entity="patient_record_transfer_request", entity_id=row.id, request=request)
        return {"id": row.id, "status": row.status}
    if not payload.selections:
        raise HTTPException(422, "At least one explicitly selected record is required")
    patient, source, dest = db.get(Patient, row.patient_id), db.get(Tenant, row.source_tenant_id), db.get(Tenant, row.destination_tenant_id)
    if not source or source.status != "active" or not dest or dest.status != "active" or _same_network(source, dest):
        raise HTTPException(409, "Network relationship changed; request cannot be approved")
    source_membership = db.query(PatientClinicMembership).filter_by(
        patient_id=row.patient_id, tenant_id=source.id, status="active"
    ).first()
    destination_membership = db.query(PatientClinicMembership).filter_by(
        patient_id=row.patient_id, tenant_id=dest.id, status="active"
    ).first()
    if not source_membership or not destination_membership:
        raise HTTPException(409, "Patient clinic membership changed; request cannot be approved")
    seen, count = set(), 0
    audit_accesses = []
    imported_keys = _destination_import_keys(db, dest.id, source.id, row.patient_id)
    for selection in payload.selections:
        kind, rid = str(selection.get("resource_type", "")), str(selection.get("record_id", ""))
        if (kind, rid) in seen or not rid.isdigit():
            raise HTTPException(422, "Invalid or duplicate record selection")
        seen.add((kind, rid))
        if (kind, rid) in imported_keys:
            continue
        rec = _find_record(db, kind, int(rid), patient, source)
        if not rec:
            raise HTTPException(404, "Selected record not found in source clinic")
        _, data, digest = _snapshot_payload(rec, kind)
        reviewed_checksum = selection.get("preview_checksum")
        if not isinstance(reviewed_checksum, str) or not reviewed_checksum:
            raise HTTPException(422, "The reviewed record checksum is required")
        if not hmac.compare_digest(digest, reviewed_checksum):
            raise HTTPException(409, "The clinical record changed after review. Reload the candidates before approving it.")
        item = db.query(PatientRecordTransferItem).filter_by(
            request_id=row.id, resource_type=kind, source_record_id=rid).with_for_update().first()
        if item and item.approved:
            continue
        if item:
            item.approved = True
            item.source_checksum = digest
        else:
            item = PatientRecordTransferItem(request_id=row.id, resource_type=kind, source_record_id=rid,
                                             approved=True, source_checksum=digest)
            db.add(item); db.flush()
        provenance = {"source_tenant_id": source.id, "source_network_id": source.network_id,
                      "source_resource_type": kind, "source_record_id": rid, "transfer_request_id": row.id,
                      "approved_by_user_id": me.id, "approved_at": now.isoformat(), "integrity": "sha256"}
        db.add(PatientTransferredRecord(request_id=row.id, transfer_item_id=item.id, patient_id=row.patient_id,
            destination_tenant_id=dest.id, source_tenant_id=source.id, source_resource_type=kind,
            source_record_id=rid, payload_json=data, checksum_sha256=digest, approved_by_id=me.id,
            approved_at=now, provenance_json=json.dumps(provenance, sort_keys=True)))
        imported_keys.add((kind, rid))
        audit_accesses.append((kind, int(rid)))
        count += 1
    candidate_keys = _candidate_keys(db, patient, source)
    row.status = _next_transfer_status(candidate_keys, imported_keys)
    row.reviewed_by_id = me.id; row.reviewed_at = now
    # Persist each export audit event in the same transaction as the imported
    # copies. A failed audit insert must roll back the transfer itself.
    for kind, record_id in audit_accesses:
        db.add(PHIAccessLog(
            tenant_id=source.id, user_id=me.id, patient_id=row.patient_id,
            action="export", resource=f"transfer_export_{kind}", resource_id=record_id,
            ip=(request.client.host if request.client else None),
            user_agent=request.headers.get("user-agent"),
        ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A selected record was imported by another approved transfer. Reload the candidates and review the remaining records.")
    log_activity(db, user_id=me.id, action="patient.record_transfer.approved_and_imported",
                 entity="patient_record_transfer_request", entity_id=row.id,
                 metadata={"approved_item_count": count, "destination_tenant_id": dest.id}, request=request)
    return {"id": row.id, "status": row.status, "transferred_records": count}

@router.get("/destination/imports")
def destination_imports(request: Request, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
                        db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    patient = _patient(db, me)
    tenant_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    if not tenant_id:
        raise HTTPException(409, "Select the destination clinic")
    query = db.query(PatientTransferredRecord).filter_by(
        patient_id=patient.id, destination_tenant_id=tenant_id
    )
    total = query.count()
    rows = query.order_by(PatientTransferredRecord.imported_at.desc(), PatientTransferredRecord.id.desc()).offset(offset).limit(limit).all()
    for imported in rows:
        actual = hashlib.sha256(imported.payload_json.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(actual, imported.checksum_sha256):
            raise HTTPException(500, "Imported record integrity verification failed")
    log_phi_batch(db, user_id=me.id, action="read", resource="patient_transferred_record",
                  accesses=[{"patient_id": patient.id, "tenant_id": tenant_id, "resource_id": row.id} for row in rows],
                  request=request)
    return {"items": [{"id": r.id, "source_tenant_id": r.source_tenant_id,
             "source_resource_type": r.source_resource_type, "source_record_id": r.source_record_id,
             "payload": json.loads(r.payload_json), "checksum_sha256": r.checksum_sha256,
             "provenance": json.loads(r.provenance_json), "imported_at": r.imported_at.isoformat()} for r in rows],
            "offset": offset, "limit": limit, "total": total, "has_more": offset + len(rows) < total}


@router.get("/destination/clinical-imports",
            dependencies=[Depends(require_permission("patients", "read", Role.ADMIN, Role.DOCTOR))])
def destination_clinical_imports(request: Request, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100),
                                 db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    # Match Clinix's existing patient visibility policy: clinic admins can read
    # clinic patients; doctors can read only patients with their own appointment
    # or medical-record relationship. Superadmins are intentionally blocked from PHI.
    block_superadmin_phi(me)
    if me.role not in {Role.ADMIN, Role.DOCTOR}:
        raise HTTPException(403, "No patient-level clinical access policy is defined for this role")
    tenant_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    if not tenant_id or me.tenant_id != tenant_id:
        raise HTTPException(403, "Destination clinic access denied")
    tenant = db.get(Tenant, tenant_id)
    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Destination clinic access denied")
    query = db.query(PatientTransferredRecord).join(
        Patient, Patient.id == PatientTransferredRecord.patient_id,
    ).join(
        User, User.id == Patient.user_id,
    ).join(
        PatientClinicMembership,
        (PatientClinicMembership.patient_id == PatientTransferredRecord.patient_id)
        & (PatientClinicMembership.tenant_id == tenant_id)
        & (PatientClinicMembership.status == "active"),
    ).filter(
        PatientTransferredRecord.destination_tenant_id == tenant_id,
        Patient.deleted_at.is_(None),
        User.deleted_at.is_(None),
    )
    if me.role == Role.DOCTOR:
        doctor = db.query(Doctor).filter(Doctor.user_id == me.id, Doctor.tenant_id == tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        record_patients = db.query(MedicalRecord.patient_id).filter(MedicalRecord.doctor_id == doctor.id)
        appointment_patients = db.query(Appointment.patient_id).filter(
            Appointment.doctor_id == doctor.id, Appointment.tenant_id == tenant_id,
            Appointment.deleted_at.is_(None),
        )
        query = query.filter(or_(
            PatientTransferredRecord.patient_id.in_(record_patients),
            PatientTransferredRecord.patient_id.in_(appointment_patients),
        ))
    total = query.count()
    rows = query.order_by(PatientTransferredRecord.imported_at.desc(), PatientTransferredRecord.id.desc()).offset(offset).limit(limit).all()
    for imported in rows:
        actual = hashlib.sha256(imported.payload_json.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(actual, imported.checksum_sha256):
            raise HTTPException(500, "Imported record integrity verification failed")
    log_phi_batch(db, user_id=me.id, action="read", resource="patient_transferred_record",
                  accesses=[{"patient_id": row.patient_id, "tenant_id": tenant_id, "resource_id": row.id} for row in rows],
                  request=request)
    return {"items": [{"id": r.id, "patient_id": r.patient_id, "source_tenant_id": r.source_tenant_id,
             "source_resource_type": r.source_resource_type, "source_record_id": r.source_record_id,
             "payload": json.loads(r.payload_json), "checksum_sha256": r.checksum_sha256,
             "provenance": json.loads(r.provenance_json), "imported_at": r.imported_at.isoformat()}
            for r in rows], "offset": offset, "limit": limit, "total": total, "has_more": offset + len(rows) < total}




# ── Platform governance: explicit source-network reviewer grants ─────────────

class NetworkAdminGrantOut(BaseModel):
    id: int
    user_id: int
    user_email: str
    user_name: str
    user_role: str
    network_id: int | None = None
    network_name: str | None = None
    tenant_id: int | None = None
    tenant_name: str | None = None
    is_active: bool
    created_at: datetime


class NetworkAdminCandidateOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class NetworkAdminGrantPage(BaseModel):
    items: list[NetworkAdminGrantOut]
    offset: int
    limit: int
    total: int
    has_more: bool


@router.get(
    "/admin/users",
    response_model=list[NetworkAdminCandidateOut],
    dependencies=[Depends(require_permission("admin", "read", Role.SUPERADMIN))],
)
def search_network_admin_candidates(
    search: str = Query(..., min_length=2, max_length=120),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Search only eligible administrator accounts; never expose general user data."""
    term = search.strip()
    if len(term) < 2:
        return []
    rows = (
        db.query(User)
        .filter(
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            User.is_blocked.is_(False),
            User.role.in_([Role.ADMIN, Role.SUPERADMIN]),
            or_(User.email.ilike(f"%{term}%"), User.full_name.ilike(f"%{term}%")),
        )
        .order_by(User.full_name.asc(), User.id.asc())
        .limit(limit)
        .all()
    )
    return [NetworkAdminCandidateOut(id=u.id, email=u.email, full_name=u.full_name or "", role=u.role) for u in rows]


@router.get(
    "/admin/grants",
    response_model=NetworkAdminGrantPage,
    dependencies=[Depends(require_permission("admin", "read", Role.SUPERADMIN))],
)
def list_network_admin_grants(
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """List grants with bounded, stable pagination."""
    query = (
        db.query(TenantNetworkAdmin, User, TenantNetwork, Tenant)
        .join(User, User.id == TenantNetworkAdmin.user_id)
        .outerjoin(TenantNetwork, TenantNetwork.id == TenantNetworkAdmin.network_id)
        .outerjoin(Tenant, Tenant.id == TenantNetworkAdmin.tenant_id)
    )
    total = query.count()
    rows = query.order_by(
        TenantNetworkAdmin.created_at.desc(), TenantNetworkAdmin.id.desc()
    ).offset(offset).limit(limit).all()
    items = [
        NetworkAdminGrantOut(
            id=grant.id, user_id=account.id, user_email=account.email,
            user_name=account.full_name or "", user_role=account.role,
            network_id=grant.network_id, network_name=network.name if network else None,
            tenant_id=grant.tenant_id, tenant_name=tenant.name if tenant else None,
            is_active=grant.is_active, created_at=grant.created_at,
        )
        for grant, account, network, tenant in rows
    ]
    return {"items": items, "offset": offset, "limit": limit, "total": total,
            "has_more": offset + len(items) < total}


@router.post(
    "/admin/grants",
    response_model=NetworkAdminGrantOut,
    status_code=201,
    dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))],
)
def create_network_admin_grant(
    payload: NetworkAdminGrantIn,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    """Grant source-review rights for exactly one network or clinic scope."""
    if (payload.network_id is None) == (payload.tenant_id is None):
        raise HTTPException(422, "Provide exactly one of network_id or tenant_id")

    account = db.query(User).filter(
        User.id == payload.user_id, User.deleted_at.is_(None),
        User.is_active.is_(True), User.is_blocked.is_(False),
        User.role.in_([Role.ADMIN, Role.SUPERADMIN]),
    ).first()
    if not account:
        raise HTTPException(404, "Active administrator account not found")

    network = None
    tenant = None
    if payload.network_id is not None:
        network = db.query(TenantNetwork).filter(TenantNetwork.id == payload.network_id).first()
        if not network:
            raise HTTPException(404, "Clinic network not found")
        scope_filter = TenantNetworkAdmin.network_id == network.id
    else:
        tenant = db.query(Tenant).filter(
            Tenant.id == payload.tenant_id, Tenant.status == "active"
        ).first()
        if not tenant:
            raise HTTPException(404, "Active clinic not found")
        scope_filter = TenantNetworkAdmin.tenant_id == tenant.id

    grant = db.query(TenantNetworkAdmin).filter(
        TenantNetworkAdmin.user_id == account.id, scope_filter
    ).with_for_update().first()
    if grant and grant.is_active:
        raise HTTPException(409, "An active grant already exists for this user and scope")

    reactivating = grant is not None
    if reactivating:
        grant.is_active = True
    else:
        grant = TenantNetworkAdmin(
            user_id=account.id, network_id=network.id if network else None,
            tenant_id=tenant.id if tenant else None, is_active=True,
        )
        db.add(grant)

    try:
        db.flush()
        log_activity(
            db, user_id=actor.id,
            action="network_admin.grant_reactivated" if reactivating else "network_admin.grant_created",
            entity="tenant_network_admin", entity_id=grant.id,
            metadata={"user_id": account.id, "network_id": grant.network_id,
                      "tenant_id": grant.tenant_id},
            request=request,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent request may have inserted the same exact-scope grant.
        raise HTTPException(409, "A grant already exists for this user and scope")
    except Exception:
        db.rollback()
        raise

    db.refresh(grant)
    return NetworkAdminGrantOut(
        id=grant.id, user_id=account.id, user_email=account.email,
        user_name=account.full_name or "", user_role=account.role,
        network_id=grant.network_id, network_name=network.name if network else None,
        tenant_id=grant.tenant_id, tenant_name=tenant.name if tenant else None,
        is_active=grant.is_active, created_at=grant.created_at,
    )


@router.delete(
    "/admin/grants/{grant_id}",
    status_code=204,
    dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))],
)
def revoke_network_admin_grant(
    grant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    """Revoke a grant while retaining its history."""
    grant = db.query(TenantNetworkAdmin).filter(
        TenantNetworkAdmin.id == grant_id
    ).with_for_update().first()
    if not grant:
        raise HTTPException(404, "Network administrator grant not found")
    if not grant.is_active:
        raise HTTPException(409, "Grant is already revoked")
    grant.is_active = False
    log_activity(
        db, user_id=actor.id, action="network_admin.grant_revoked",
        entity="tenant_network_admin", entity_id=grant.id,
        metadata={"user_id": grant.user_id, "network_id": grant.network_id,
                  "tenant_id": grant.tenant_id},
        request=request,
    )
    db.commit()
    return None
