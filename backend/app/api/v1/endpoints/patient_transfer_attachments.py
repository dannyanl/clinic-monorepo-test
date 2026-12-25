"""Controlled binary attachment transfer and destination-only retrieval."""
import hashlib
import hmac
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import String, and_, cast, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.api.v1.endpoints.patient_record_transfers import _origin_request, _snapshot_payload
from app.config.settings import settings
from app.core.audit import log_activity
from app.core.permissions import Role
from app.core.phi_audit import log_phi_batch
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import (
    Appointment, Doctor, MedicalRecord, Patient, PatientClinicMembership,
    PatientDocument, PatientRecordTransferItem, PatientRecordTransferRequest,
    PatientTransferredAttachment, PatientTransferredRecord, PHIAccessLog,
    Tenant, TenantNetworkAdmin, User,
)
from app.services.medical_file_validation import validate_medical_upload
from app.services.storage_service import delete_stored_file, read_stored_file, save_bytes

router = APIRouter()
_ALLOWED_MIME = {
    "application/pdf", "image/jpeg", "image/png", "image/webp",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "text/plain",
}


def _safe_name(value: str | None) -> str:
    name = (value or "medical-document").replace("\\", "/").split("/")[-1].strip()
    name = "".join(char for char in name if char.isalnum() or char in "._- ()")
    if not name or name in {".", ".."}:
        return "medical-document"
    return name[:255]


def _ensure_transfer_not_expired(transfer: PatientRecordTransferRequest) -> None:
    """Prevent attachment exports after the patient-approved transfer window."""
    expires_at = transfer.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(410, "The patient-approved transfer request has expired")


def _read_document(document: PatientDocument) -> bytes:
    try:
        if document.file_data is not None:
            payload = bytes(document.file_data)
        else:
            payload = read_stored_file(document.file_path)
    except (FileNotFoundError, PermissionError, ValueError) as exc:
        raise HTTPException(404, "Source attachment bytes are unavailable") from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, "Private source attachment storage is temporarily unavailable") from exc
    if not payload:
        raise HTTPException(422, "The source attachment is empty")
    if len(payload) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, "The source attachment exceeds the configured transfer limit")
    mime = document.mime_type or ""
    if mime not in _ALLOWED_MIME or not validate_medical_upload(document.file_name, mime, payload):
        raise HTTPException(415, "The source attachment failed medical-file validation")
    if document.file_size is not None and document.file_size != len(payload):
        raise HTTPException(409, "The source attachment size changed; review it again")
    return payload


def _destination_scope(db: Session, user: User, patient_id: int, tenant_id: int):
    block_superadmin_phi(user)
    patient = db.query(Patient).filter(
        Patient.id == patient_id, Patient.deleted_at.is_(None),
        Patient.user.has(User.deleted_at.is_(None)),
    ).first()
    tenant = db.get(Tenant, tenant_id)
    if not patient or not tenant or tenant.status != "active":
        raise HTTPException(404, "Transferred attachment not found")

    membership = db.query(PatientClinicMembership).filter_by(
        patient_id=patient.id, tenant_id=tenant_id, status="active"
    ).first()
    if not membership:
        raise HTTPException(403, "Active destination clinic membership required")

    if user.role == Role.PATIENT:
        if patient.user_id != user.id:
            raise HTTPException(404, "Transferred attachment not found")
        return patient

    if user.role not in {Role.ADMIN, Role.DOCTOR}:
        raise HTTPException(403, "No patient-level attachment access policy is defined for this role")
    if user.tenant_id != tenant_id:
        raise HTTPException(403, "Destination clinic access denied")
    require_permission("patients", "read", Role.ADMIN, Role.DOCTOR)(user, db)
    if user.role == Role.DOCTOR:
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == tenant_id
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        record_patient = db.query(MedicalRecord.id).filter(
            MedicalRecord.patient_id == patient.id,
            MedicalRecord.doctor_id == doctor.id,
        ).first()
        appointment_patient = db.query(Appointment.id).filter(
            Appointment.patient_id == patient.id,
            Appointment.doctor_id == doctor.id,
            Appointment.tenant_id == tenant_id,
            Appointment.deleted_at.is_(None),
        ).first()
        if not record_patient and not appointment_patient:
            raise HTTPException(403, "Access denied to this patient's transferred attachments")
    return patient


@router.get("/origin/pending-attachments")
def list_pending_source_attachments(
    request: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """List approved patient-document binaries that still need a destination copy."""
    grants = db.query(TenantNetworkAdmin).filter_by(user_id=me.id, is_active=True).all()
    if not grants:
        raise HTTPException(403, "Explicit source-network or source-clinic grant required")
    networks = [grant.network_id for grant in grants if grant.network_id is not None]
    tenants = [grant.tenant_id for grant in grants if grant.tenant_id is not None]
    scopes = []
    if networks:
        scopes.append(PatientRecordTransferRequest.source_network_id.in_(networks))
    if tenants:
        scopes.append(PatientRecordTransferRequest.source_tenant_id.in_(tenants))
    if not scopes:
        raise HTTPException(403, "Explicit source-network or source-clinic grant required")

    query = db.query(
        PatientRecordTransferRequest,
        PatientRecordTransferItem,
        PatientDocument,
    ).join(
        PatientRecordTransferItem,
        PatientRecordTransferItem.request_id == PatientRecordTransferRequest.id,
    ).join(
        PatientDocument,
        and_(
            cast(PatientDocument.id, String) == PatientRecordTransferItem.source_record_id,
            PatientDocument.patient_id == PatientRecordTransferRequest.patient_id,
            PatientDocument.tenant_id == PatientRecordTransferRequest.source_tenant_id,
        ),
    ).join(
        PatientTransferredRecord,
        and_(
            PatientTransferredRecord.request_id == PatientRecordTransferRequest.id,
            PatientTransferredRecord.patient_id == PatientRecordTransferRequest.patient_id,
            PatientTransferredRecord.destination_tenant_id == PatientRecordTransferRequest.destination_tenant_id,
            PatientTransferredRecord.source_tenant_id == PatientRecordTransferRequest.source_tenant_id,
            PatientTransferredRecord.source_resource_type == "patient_document",
            PatientTransferredRecord.source_record_id == PatientRecordTransferItem.source_record_id,
        ),
    ).outerjoin(
        PatientTransferredAttachment,
        and_(
            PatientTransferredAttachment.destination_tenant_id == PatientRecordTransferRequest.destination_tenant_id,
            PatientTransferredAttachment.source_tenant_id == PatientRecordTransferRequest.source_tenant_id,
            PatientTransferredAttachment.source_document_id == PatientDocument.id,
        ),
    ).filter(
        or_(*scopes),
        PatientRecordTransferItem.resource_type == "patient_document",
        PatientRecordTransferItem.approved.is_(True),
        PatientTransferredAttachment.id.is_(None),
        PatientRecordTransferRequest.status.in_(["approved_partially", "transferred"]),
        PatientRecordTransferRequest.expires_at > datetime.now(timezone.utc),
    )
    total = query.count()
    rows = query.order_by(
        PatientRecordTransferRequest.submitted_at.asc(),
        PatientRecordTransferItem.id.asc(),
    ).offset(offset).limit(limit).all()
    for transfer, item, document in rows:
        db.add(PHIAccessLog(
            tenant_id=transfer.source_tenant_id,
            user_id=me.id,
            patient_id=transfer.patient_id,
            action="read",
            resource="transfer_attachment_pending",
            resource_id=document.id,
            ip=(request.client.host if request.client else None),
            user_agent=request.headers.get("user-agent"),
        ))
    if rows:
        db.commit()
    return {
        "items": [{
            "request_id": transfer.id,
            "document_id": document.id,
            "patient_id": transfer.patient_id,
            "destination_tenant_id": transfer.destination_tenant_id,
            "file_name": _safe_name(document.file_name),
            "mime_type": document.mime_type,
            "file_size": document.file_size,
            "source_tenant_id": transfer.source_tenant_id,
        } for transfer, _item, document in rows],
        "offset": offset, "limit": limit, "total": total,
        "has_more": offset + len(rows) < total,
    }


@router.post("/origin/{request_id}/attachments/{document_id}/approve", status_code=201)
def approve_and_copy_attachment(
    request_id: int,
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Copy one patient document only after a source administrator explicitly approves it."""
    transfer = _origin_request(db, request_id, me)
    _ensure_transfer_not_expired(transfer)
    if transfer.status not in {"approved_partially", "transferred"}:
        raise HTTPException(409, "The clinical record selection must be approved first")
    document = db.query(PatientDocument).filter_by(
        id=document_id, patient_id=transfer.patient_id,
        tenant_id=transfer.source_tenant_id,
    ).first()
    if not document:
        raise HTTPException(404, "Source attachment not found")

    item = db.query(PatientRecordTransferItem).filter_by(
        request_id=transfer.id, resource_type="patient_document",
        source_record_id=str(document.id), approved=True,
    ).first()
    imported_record = db.query(PatientTransferredRecord).filter_by(
        request_id=transfer.id, patient_id=transfer.patient_id,
        source_tenant_id=transfer.source_tenant_id,
        destination_tenant_id=transfer.destination_tenant_id,
        source_resource_type="patient_document", source_record_id=str(document.id),
    ).first()
    if not item or not imported_record:
        raise HTTPException(403, "The document metadata has not been explicitly approved for this transfer")

    reviewed_payload, _serialized, current_review_checksum = _snapshot_payload(document, "patient_document")
    if not item.source_checksum or not hmac.compare_digest(current_review_checksum, item.source_checksum):
        raise HTTPException(409, "The source attachment changed after review; reload and approve it again")

    existing = db.query(PatientTransferredAttachment).filter_by(
        destination_tenant_id=transfer.destination_tenant_id,
        source_tenant_id=transfer.source_tenant_id,
        source_document_id=document_id,
    ).first()
    if existing:
        if existing.patient_id != transfer.patient_id:
            raise HTTPException(409, "Attachment transfer identity conflict")
        return {"id": existing.id, "status": "already_transferred",
                "checksum_sha256": existing.checksum_sha256}

    source = db.get(Tenant, transfer.source_tenant_id)
    destination = db.get(Tenant, transfer.destination_tenant_id)
    if not source or source.status != "active" or not destination or destination.status != "active":
        raise HTTPException(409, "Source or destination clinic is no longer active")
    if not db.query(PatientClinicMembership).filter_by(
        patient_id=transfer.patient_id, tenant_id=source.id, status="active"
    ).first() or not db.query(PatientClinicMembership).filter_by(
        patient_id=transfer.patient_id, tenant_id=destination.id, status="active"
    ).first():
        raise HTTPException(409, "Patient membership changed; attachment transfer is blocked")

    stored_path = None
    try:
        payload = _read_document(document)
        digest = hashlib.sha256(payload).hexdigest()
        reviewed_binary_digest = reviewed_payload.get("attachment_sha256")
        if not isinstance(reviewed_binary_digest, str) or not hmac.compare_digest(digest, reviewed_binary_digest):
            raise HTTPException(409, "The source attachment bytes changed after review")
        stored_path, stored_size = save_bytes(
            payload,
            subdir=f"tenant_{destination.id}/patient_{transfer.patient_id}/transferred_attachments",
            filename=document.file_name,
            content_type=document.mime_type,
        )
        provenance = {
            "transfer_request_id": transfer.id,
            "transferred_record_id": imported_record.id,
            "source_tenant_id": source.id,
            "destination_tenant_id": destination.id,
            "source_document_id": document.id,
            "approved_by_user_id": me.id,
            "approved_at": imported_record.approved_at.isoformat(),
            "copied_by_user_id": me.id,
            "copied_at": datetime.now(timezone.utc).isoformat(),
            "integrity": "sha256",
        }
        attachment = PatientTransferredAttachment(
            transferred_record_id=imported_record.id,
            patient_id=transfer.patient_id,
            source_tenant_id=source.id,
            destination_tenant_id=destination.id,
            source_document_id=document.id,
            storage_path=stored_path,
            file_name=_safe_name(document.file_name),
            mime_type=document.mime_type,
            file_size=stored_size,
            checksum_sha256=digest,
            provenance_json=json.dumps(provenance, sort_keys=True),
        )
        db.add(attachment)
        db.add(PHIAccessLog(
            tenant_id=source.id, user_id=me.id, patient_id=transfer.patient_id,
            action="export", resource="transfer_attachment_export",
            resource_id=document.id,
            ip=(request.client.host if request.client else None),
            user_agent=request.headers.get("user-agent"),
        ))
        db.flush()
        db.commit()
    except IntegrityError:
        db.rollback()
        if stored_path:
            try:
                delete_stored_file(stored_path)
            except Exception:
                pass
        existing = db.query(PatientTransferredAttachment).filter_by(
            destination_tenant_id=transfer.destination_tenant_id,
            source_tenant_id=transfer.source_tenant_id,
            source_document_id=document_id,
        ).first()
        if existing:
            return {"id": existing.id, "status": "already_transferred",
                    "checksum_sha256": existing.checksum_sha256}
        raise HTTPException(409, "Attachment was transferred concurrently; reload the transfer")
    except Exception:
        db.rollback()
        if stored_path:
            try:
                delete_stored_file(stored_path)
            except Exception:
                pass
        raise

    log_activity(
        db, user_id=me.id, action="patient.record_transfer.attachment_copied",
        entity="patient_transferred_attachment", entity_id=attachment.id,
        metadata={"transfer_request_id": transfer.id,
                  "destination_tenant_id": destination.id,
                  "file_size": stored_size, "checksum_sha256": digest},
        request=request,
    )
    return {"id": attachment.id, "status": "transferred",
            "file_size": stored_size, "checksum_sha256": digest}


@router.get("/destination/attachments")
def list_destination_attachments(
    request: Request,
    transferred_record_id: int | None = Query(None, ge=1),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    if not tenant_id:
        raise HTTPException(409, "Select the destination clinic")
    tenant = db.get(Tenant, tenant_id)
    if not tenant or tenant.status != "active":
        raise HTTPException(403, "Destination clinic access denied")

    query = db.query(PatientTransferredAttachment).join(
        Patient, Patient.id == PatientTransferredAttachment.patient_id,
    ).join(
        User, User.id == Patient.user_id,
    ).join(
        PatientClinicMembership,
        (PatientClinicMembership.patient_id == PatientTransferredAttachment.patient_id)
        & (PatientClinicMembership.tenant_id == tenant_id)
        & (PatientClinicMembership.status == "active"),
    ).filter(
        PatientTransferredAttachment.destination_tenant_id == tenant_id,
        Patient.deleted_at.is_(None),
        User.deleted_at.is_(None),
    )
    if me.role == Role.PATIENT:
        patient = db.query(Patient).filter(
            Patient.user_id == me.id, Patient.deleted_at.is_(None)
        ).first()
        if not patient:
            raise HTTPException(404, "Patient identity not found")
        query = query.filter(PatientTransferredAttachment.patient_id == patient.id)
    elif me.role in {Role.ADMIN, Role.DOCTOR}:
        block_superadmin_phi(me)
        if me.tenant_id != tenant_id:
            raise HTTPException(403, "Destination clinic access denied")
        require_permission("patients", "read", Role.ADMIN, Role.DOCTOR)(me, db)
        if me.role == Role.DOCTOR:
            doctor = db.query(Doctor).filter(
                Doctor.user_id == me.id, Doctor.tenant_id == tenant_id
            ).first()
            if not doctor:
                raise HTTPException(403, "Doctor profile required")
            record_patients = db.query(MedicalRecord.patient_id).filter(
                MedicalRecord.doctor_id == doctor.id
            )
            appointment_patients = db.query(Appointment.patient_id).filter(
                Appointment.doctor_id == doctor.id,
                Appointment.tenant_id == tenant_id,
                Appointment.deleted_at.is_(None),
            )
            query = query.filter(or_(
                PatientTransferredAttachment.patient_id.in_(record_patients),
                PatientTransferredAttachment.patient_id.in_(appointment_patients),
            ))
    else:
        raise HTTPException(403, "No patient-level attachment access policy is defined for this role")

    if transferred_record_id is not None:
        query = query.filter(
            PatientTransferredAttachment.transferred_record_id == transferred_record_id
        )
    total = query.count()
    rows = query.order_by(
        PatientTransferredAttachment.created_at.desc(),
        PatientTransferredAttachment.id.desc(),
    ).offset(offset).limit(limit).all()
    log_phi_batch(
        db, user_id=me.id, action="read", resource="patient_transferred_attachment",
        accesses=[{"patient_id": row.patient_id, "tenant_id": tenant_id,
                   "resource_id": row.id} for row in rows],
        request=request,
    )
    return {
        "items": [{
            "id": row.id, "transferred_record_id": row.transferred_record_id,
            "file_name": row.file_name, "mime_type": row.mime_type,
            "file_size": row.file_size, "checksum_sha256": row.checksum_sha256,
            "provenance": json.loads(row.provenance_json),
            "created_at": row.created_at.isoformat(),
        } for row in rows],
        "offset": offset, "limit": limit, "total": total,
        "has_more": offset + len(rows) < total,
    }

@router.get("/destination/attachments/{attachment_id}/download")
def download_destination_attachment(
    attachment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    tenant_id = getattr(me, "active_tenant_id", None) or me.tenant_id
    attachment = db.query(PatientTransferredAttachment).filter_by(
        id=attachment_id, destination_tenant_id=tenant_id
    ).first()
    if not attachment:
        raise HTTPException(404, "Transferred attachment not found")
    _destination_scope(db, me, attachment.patient_id, tenant_id)
    try:
        payload = read_stored_file(attachment.storage_path)
    except (FileNotFoundError, PermissionError, ValueError):
        raise HTTPException(404, "Transferred attachment file not found")
    except (OSError, RuntimeError):
        raise HTTPException(503, "Private attachment storage is temporarily unavailable")
    actual = hashlib.sha256(payload).hexdigest()
    if len(payload) != attachment.file_size or not hmac.compare_digest(actual, attachment.checksum_sha256):
        raise HTTPException(500, "Transferred attachment integrity verification failed")
    log_phi_batch(
        db, user_id=me.id, action="download", resource="patient_transferred_attachment",
        accesses=[{"patient_id": attachment.patient_id, "tenant_id": tenant_id,
                   "resource_id": attachment.id}],
        request=request,
    )
    return Response(
        content=payload,
        media_type=attachment.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{_safe_name(attachment.file_name)}"',
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )
