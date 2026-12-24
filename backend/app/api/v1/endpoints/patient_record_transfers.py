"""Patient-controlled, source-network-approved cross-network record exchange."""
import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import inspect, or_
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user
from app.core.audit import log_activity
from app.core.permissions import Role
from app.database.database import get_db
from app.models import (
    ClinicalEncounter, ClinicalOrder, EmergencyVisit, ImagingReport, ImagingStudy,
    InpatientAdmission, LabOrder, LabResult, MedicalRecord, Patient, PatientClinicMembership,
    PatientDocument, PathologyCase, PathologyReport, PatientRecordTransferItem,
    PatientRecordTransferRequest, PatientTransferredRecord, SurgicalCase, Tenant,
    TenantNetworkAdmin, User,
)
router = APIRouter()
EXPIRY_DAYS = 14
EXCLUDED = {"file_data", "file_path", "storage_path", "password", "hashed_password", "token", "secret"}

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
    if user.role == Role.SUPERADMIN:
        return True
    q = db.query(TenantNetworkAdmin).filter_by(user_id=user.id, is_active=True)
    q = q.filter(TenantNetworkAdmin.network_id == tenant.network_id) if tenant.network_id is not None else q.filter(TenantNetworkAdmin.tenant_id == tenant.id)
    return q.first() is not None

def _origin_request(db, request_id, user):
    row = db.get(PatientRecordTransferRequest, request_id)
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

def _snapshot(record):
    out = {}
    for col in inspect(record.__class__).columns:
        name = col.key
        if name in EXCLUDED or any(x in name.lower() for x in ("password", "token", "secret", "storage_path", "file_path")):
            continue
        out[name] = _json(getattr(record, name))
    return out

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

def _available(db, patient, source):
    out = []
    for kind, model in DIRECT.items():
        if not hasattr(model, "patient_id"):
            continue
        q = db.query(model).filter(model.patient_id == patient.id)
        if hasattr(model, "tenant_id"):
            q = q.filter(model.tenant_id == source.id)
        elif model is MedicalRecord and patient.tenant_id != source.id:
            continue
        for rec in q.order_by(model.id.desc()).limit(250).all():
            data = _snapshot(rec)
            summary = data.get("title") or data.get("study_name") or data.get("procedure_name") or data.get("chief_complaint") or data.get("encounter_type") or kind
            out.append({"resource_type": kind, "record_id": str(rec.id), "summary": str(summary)[:180],
                        "recorded_at": data.get("created_at") or data.get("started_at") or data.get("admitted_at")})
    for kind, (model, parent, fk) in NESTED.items():
        q = db.query(model).join(parent, getattr(model, fk) == parent.id).filter(
            parent.patient_id == patient.id, parent.tenant_id == source.id)
        for rec in q.order_by(model.id.desc()).limit(250).all():
            data = _snapshot(rec)
            out.append({"resource_type": kind, "record_id": str(rec.id), "summary": kind,
                        "recorded_at": data.get("created_at")})
    return out[:1000]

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
    existing = db.query(PatientRecordTransferRequest).filter_by(patient_id=patient.id, idempotency_key=payload.idempotency_key).first()
    if existing:
        return {"id": existing.id, "status": existing.status, "expires_at": existing.expires_at.isoformat()}
    now = datetime.now(timezone.utc)
    row = PatientRecordTransferRequest(patient_id=patient.id, source_tenant_id=source.id, destination_tenant_id=dest.id,
        source_network_id=source.network_id, destination_network_id=dest.network_id, status="submitted",
        reason=payload.reason, patient_consent_at=now, expires_at=now + timedelta(days=EXPIRY_DAYS),
        idempotency_key=payload.idempotency_key)
    db.add(row)
    db.flush()
    log_activity(db, user_id=me.id, action="patient.record_transfer.submitted", entity="patient_record_transfer_request",
                 entity_id=row.id, metadata={"source_tenant_id": source.id, "destination_tenant_id": dest.id}, request=request)
    db.refresh(row)
    return {"id": row.id, "status": row.status, "expires_at": row.expires_at.isoformat()}


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: int, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    patient = _patient(db, me)
    row = db.query(PatientRecordTransferRequest).filter_by(id=request_id, patient_id=patient.id).first()
    if not row:
        raise HTTPException(404, "Transfer request not found")
    if row.status not in {"submitted", "under_review", "needs_clarification"}:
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
    if me.role == Role.SUPERADMIN:
        q = db.query(PatientRecordTransferRequest)
    else:
        scopes = db.query(TenantNetworkAdmin).filter_by(user_id=me.id, is_active=True).all()
        if not scopes:
            raise HTTPException(403, "Network administrator role required")
        conditions = []
        networks = [s.network_id for s in scopes if s.network_id is not None]
        tenants = [s.tenant_id for s in scopes if s.tenant_id is not None]
        if networks:
            conditions.append(PatientRecordTransferRequest.source_network_id.in_(networks))
        if tenants:
            conditions.append(PatientRecordTransferRequest.source_tenant_id.in_(tenants))
        q = db.query(PatientRecordTransferRequest).filter(or_(*conditions))
    rows = q.filter(PatientRecordTransferRequest.status.in_(["submitted", "under_review", "needs_clarification"])).order_by(PatientRecordTransferRequest.submitted_at.asc()).limit(200).all()
    return [{"id": r.id, "patient_id": r.patient_id, "source_tenant_id": r.source_tenant_id,
             "destination_tenant_id": r.destination_tenant_id, "status": r.status,
             "submitted_at": r.submitted_at.isoformat(), "expires_at": r.expires_at.isoformat()} for r in rows]

@router.get("/origin/{request_id}/available-records")
def available_records(request_id: int, request: Request, db: Session = Depends(get_db),
                      me: User = Depends(get_current_active_user)):
    row = _origin_request(db, request_id, me)
    if row.status not in {"submitted", "under_review", "needs_clarification"}:
        raise HTTPException(409, "Request is no longer reviewable")
    if row.expires_at <= datetime.now(timezone.utc):
        row.status = "expired"; db.commit()
        raise HTTPException(410, "Request expired")
    row.status = "under_review"; db.commit()
    records = _available(db, db.get(Patient, row.patient_id), db.get(Tenant, row.source_tenant_id))
    log_activity(db, user_id=me.id, action="patient.record_transfer.records_reviewed",
                 entity="patient_record_transfer_request", entity_id=row.id,
                 metadata={"candidate_count": len(records)}, request=request)
    return records

@router.post("/origin/{request_id}/decision")
def decide(request_id: int, payload: TransferDecisionIn, request: Request,
           db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    row = _origin_request(db, request_id, me)
    if row.status not in {"submitted", "under_review", "needs_clarification"}:
        raise HTTPException(409, "Request is no longer reviewable")
    now = datetime.now(timezone.utc)
    if row.expires_at <= now:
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
    if not source or not dest or _same_network(source, dest):
        raise HTTPException(409, "Network relationship changed; request cannot be approved")
    seen, count = set(), 0
    for selection in payload.selections:
        kind, rid = str(selection.get("resource_type", "")), str(selection.get("record_id", ""))
        if (kind, rid) in seen or not rid.isdigit():
            raise HTTPException(422, "Invalid or duplicate record selection")
        seen.add((kind, rid))
        rec = _find_record(db, kind, int(rid), patient, source)
        if not rec:
            raise HTTPException(404, "Selected record not found in source clinic")
        data = json.dumps(_snapshot(rec), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(data.encode("utf-8")).hexdigest()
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
        count += 1
    candidate_keys = {(x["resource_type"], x["record_id"]) for x in _available(db, patient, source)}
    row.status = "transferred" if candidate_keys.issubset(seen) else "approved_partially"
    row.reviewed_by_id = me.id; row.reviewed_at = now
    db.commit()
    log_activity(db, user_id=me.id, action="patient.record_transfer.approved_and_imported",
                 entity="patient_record_transfer_request", entity_id=row.id,
                 metadata={"approved_item_count": count, "destination_tenant_id": dest.id}, request=request)
    return {"id": row.id, "status": row.status, "transferred_records": count}

@router.get("/destination/imports")
def destination_imports(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    patient = _patient(db, me)
    tenant_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    if not tenant_id:
        raise HTTPException(409, "Select the destination clinic")
    rows = db.query(PatientTransferredRecord).filter_by(patient_id=patient.id, destination_tenant_id=tenant_id).order_by(PatientTransferredRecord.imported_at.desc()).limit(500).all()
    for imported in rows:
        actual = hashlib.sha256(imported.payload_json.encode("utf-8")).hexdigest()
        if actual != imported.checksum_sha256:
            raise HTTPException(500, "Imported record integrity verification failed")
    log_activity(db, user_id=me.id, action="patient.record_transfer.imports_accessed",
                 entity="patient_transferred_record", metadata={"count": len(rows), "destination_tenant_id": tenant_id})
    return [{"id": r.id, "source_tenant_id": r.source_tenant_id, "source_resource_type": r.source_resource_type,
             "source_record_id": r.source_record_id, "payload": json.loads(r.payload_json),
             "checksum_sha256": r.checksum_sha256, "provenance": json.loads(r.provenance_json),
             "imported_at": r.imported_at.isoformat()} for r in rows]

@router.post("/admin/network-admins", status_code=201)
def grant_network_admin(payload: NetworkAdminGrantIn, request: Request,
                        db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    if me.role != Role.SUPERADMIN:
        raise HTTPException(403, "Platform superadmin required")
    if (payload.network_id is None) == (payload.tenant_id is None):
        raise HTTPException(422, "Provide exactly one network_id or tenant_id")
    user = db.get(User, payload.user_id)
    if not user or not user.is_active or user.role == Role.PATIENT:
        raise HTTPException(404, "Active staff user not found")
    if payload.network_id is not None:
        from app.models import TenantNetwork
        if not db.get(TenantNetwork, payload.network_id):
            raise HTTPException(404, "Network not found")
        scope = {"network_id": payload.network_id, "tenant_id": None, "user_id": user.id}
    else:
        if not db.get(Tenant, payload.tenant_id):
            raise HTTPException(404, "Clinic not found")
        scope = {"network_id": None, "tenant_id": payload.tenant_id, "user_id": user.id}
    existing = db.query(TenantNetworkAdmin).filter_by(**scope).first()
    if existing: existing.is_active = True
    else: db.add(TenantNetworkAdmin(**scope, is_active=True))
    db.commit()
    log_activity(db, user_id=me.id, action="patient.record_transfer.network_admin_granted",
                 entity="tenant_network_admin", metadata={"user_id": user.id, **scope}, request=request)
    return {"user_id": user.id, **scope, "active": True}

@router.delete("/admin/network-admins/{grant_id}")
def revoke_network_admin(grant_id: int, request: Request, db: Session = Depends(get_db),
                         me: User = Depends(get_current_active_user)):
    if me.role != Role.SUPERADMIN:
        raise HTTPException(403, "Platform superadmin required")
    grant = db.get(TenantNetworkAdmin, grant_id)
    if not grant:
        raise HTTPException(404, "Network administrator grant not found")
    grant.is_active = False
    db.commit()
    log_activity(db, user_id=me.id, action="patient.record_transfer.network_admin_revoked",
                 entity="tenant_network_admin", entity_id=grant.id, request=request)
    return {"id": grant.id, "active": False}
