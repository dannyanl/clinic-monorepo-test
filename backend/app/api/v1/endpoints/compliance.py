import base64
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import (
    Appointment,
    Attachment,
    ClinicInvoice,
    ConsentSignature,
    DataExportRequest,
    DataRetentionPolicy,
    InsuranceClaim,
    MedicalCertificate,
    MedicalRecord,
    Patient,
    PatientDocument,
    PatientInsurance,
    Payment,
    PHIAccessLog,
    PolicyAcceptance,
    PrivacyPolicy,
    Prescription,
    RefreshToken,
    User,
)
from app.models.clinic_billing import ClinicInvoiceItem, ClinicInvoicePayment

router = APIRouter()

RETENTION_CATEGORIES = {
    "appointments",
    "medical_records",
    "patient_documents",
    "consent_signatures",
    "audit_logs",
    "billing_records",
}
RECTIFIABLE_USER_FIELDS = {"full_name", "phone"}
RECTIFIABLE_PATIENT_FIELDS = {
    "dni", "birth_date", "country_code", "preferred_lang",
}


def _iso(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    return value


def _row_data(row, *, exclude: set[str] | None = None) -> dict[str, Any]:
    excluded = exclude or set()
    return {
        column.name: _iso(getattr(row, column.name))
        for column in row.__table__.columns
        if column.name not in excluded
    }


# --- Privacy / Terms ---
class PolicyIn(BaseModel):
    kind: Literal["privacy", "terms", "dpa"]
    version: str = Field(min_length=1, max_length=32)
    content: str = Field(min_length=1, max_length=50000)


class AcceptIn(BaseModel):
    policy_id: int = Field(ge=1)


@router.get("/policies/active")
def active_policies(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    rows = db.query(PrivacyPolicy).filter(
        PrivacyPolicy.active == "true",
        or_(PrivacyPolicy.tenant_id.is_(None), PrivacyPolicy.tenant_id == user.tenant_id),
    ).order_by(PrivacyPolicy.kind, PrivacyPolicy.effective_at.desc()).all()
    return [
        {"id": row.id, "kind": row.kind, "version": row.version,
         "content": row.content, "effective_at": row.effective_at}
        for row in rows
    ]


@router.post("/policies", status_code=201,
             dependencies=[Depends(require_permission("admin", "write", "admin"))])
def create_policy(
    payload: PolicyIn,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if not user.tenant_id:
        raise HTTPException(403, "Clinic membership required")
    db.query(PrivacyPolicy).filter(
        PrivacyPolicy.kind == payload.kind,
        PrivacyPolicy.active == "true",
        PrivacyPolicy.tenant_id == user.tenant_id,
    ).update({PrivacyPolicy.active: "false"}, synchronize_session=False)
    obj = PrivacyPolicy(**payload.model_dump(), tenant_id=user.tenant_id)
    db.add(obj)
    db.flush()
    log_activity(
        db, user_id=user.id, action="privacy.policy.created",
        entity="privacy_policy", entity_id=obj.id,
        metadata={"kind": obj.kind, "version": obj.version},
    )
    return {"id": obj.id}


@router.post("/policies/accept")
def accept_policy(
    payload: AcceptIn,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    pol = db.get(PrivacyPolicy, payload.policy_id)
    if not pol or pol.active != "true" or pol.tenant_id not in (None, user.tenant_id):
        raise HTTPException(404, "Not found")
    existing = db.query(PolicyAcceptance).filter(
        PolicyAcceptance.user_id == user.id,
        PolicyAcceptance.policy_id == pol.id,
    ).first()
    if existing:
        return {"detail": "accepted", "accepted_at": existing.accepted_at}
    db.add(PolicyAcceptance(
        user_id=user.id, policy_id=pol.id,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    ))
    log_activity(
        db, user_id=user.id, action="privacy.policy.accepted",
        entity="privacy_policy", entity_id=pol.id, request=request,
    )
    return {"detail": "accepted"}


@router.get("/policies/me/pending")
def my_pending_policies(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    accepted_ids = {
        row.policy_id for row in
        db.query(PolicyAcceptance).filter(PolicyAcceptance.user_id == user.id).all()
    }
    rows = db.query(PrivacyPolicy).filter(
        PrivacyPolicy.active == "true",
        or_(PrivacyPolicy.tenant_id.is_(None), PrivacyPolicy.tenant_id == user.tenant_id),
    ).all()
    return [
        {"id": row.id, "kind": row.kind, "version": row.version}
        for row in rows if row.id not in accepted_ids
    ]


# --- Immutable PHI access audit ---
@router.get(
    "/phi-access-logs",
    dependencies=[Depends(require_permission("admin", "read", "admin"))],
)
def phi_logs(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
    patient_id: int | None = Query(None, ge=1),
    action: str | None = Query(None, max_length=32),
    limit: int = Query(200, ge=1, le=1000),
):
    scope = tenant_scope_ids(user, db)
    query = db.query(PHIAccessLog).filter(
        PHIAccessLog.tenant_id.in_(scope)
    ).order_by(PHIAccessLog.created_at.desc(), PHIAccessLog.id.desc())
    if patient_id is not None:
        query = query.filter(PHIAccessLog.patient_id == patient_id)
    if action:
        query = query.filter(PHIAccessLog.action == action)
    rows = query.limit(limit).all()
    # Audit the audit-log read itself. A null patient_id means the query covered
    # the clinic audit stream rather than one patient's chart.
    log_phi(
        db, user_id=user.id, patient_id=patient_id, action="read",
        resource="phi_access_logs", tenant_id=user.tenant_id, request=request,
    )
    return [
        {"id": row.id, "user_id": row.user_id, "patient_id": row.patient_id,
         "action": row.action, "resource": row.resource, "resource_id": row.resource_id,
         "purpose": row.purpose, "ip": row.ip, "user_agent": row.user_agent,
         "created_at": row.created_at}
        for row in rows
    ]


# --- Personal data requests ---
class DataRequestIn(BaseModel):
    kind: Literal["export", "rectification", "delete"]
    notes: str | None = Field(default=None, max_length=2000)
    requested_changes: dict[str, Any] | None = None


class DataRequestReviewIn(BaseModel):
    status: Literal["approved", "rejected"] = "approved"
    decision_notes: str | None = Field(default=None, max_length=4000)


def _request_out(row: DataExportRequest, email: str | None = None) -> dict[str, Any]:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "user_email": email,
        "kind": row.kind,
        "type": row.kind,
        "status": row.status,
        "notes": row.notes,
        "requested_changes": row.requested_changes,
        "decision_notes": row.decision_notes,
        "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
        "resolved_at": row.resolved_at,
    }


def _patient_for_user(db: Session, user: User) -> Patient | None:
    return db.query(Patient).filter(
        Patient.user_id == user.id,
        Patient.tenant_id == user.tenant_id,
    ).first()


@router.post("/data-requests", status_code=201)
@router.post("/me/data-request", status_code=201, include_in_schema=False)
def create_request(
    payload: DataRequestIn,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    if payload.kind == "rectification":
        if not payload.requested_changes:
            raise HTTPException(422, "Rectification requires requested_changes")
        allowed = RECTIFIABLE_USER_FIELDS | RECTIFIABLE_PATIENT_FIELDS
        unsupported = set(payload.requested_changes) - allowed
        if unsupported:
            raise HTTPException(
                422,
                "Unsupported correction fields: " + ", ".join(sorted(unsupported)),
            )
    elif payload.requested_changes:
        raise HTTPException(422, "requested_changes is only valid for rectification")

    row = DataExportRequest(
        user_id=user.id,
        tenant_id=user.tenant_id,
        kind=payload.kind,
        status="pending",
        notes=payload.notes.strip() if payload.notes else None,
        requested_changes=payload.requested_changes,
    )
    db.add(row)
    db.flush()
    patient = _patient_for_user(db, user)
    if patient:
        log_phi(
            db, user_id=user.id, patient_id=patient.id, action="create",
            resource="privacy_request", resource_id=row.id,
            tenant_id=patient.tenant_id, request=request,
        )
    else:
        log_activity(
            db, user_id=user.id, action="privacy.request.created",
            entity="data_export_request", entity_id=row.id,
            metadata={"kind": row.kind}, request=request,
        )
    return {"id": row.id, "kind": row.kind, "status": row.status}


@router.get("/me/data-requests")
def my_data_requests(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    rows = db.query(DataExportRequest).filter(
        DataExportRequest.user_id == user.id,
        DataExportRequest.tenant_id == user.tenant_id,
    ).order_by(DataExportRequest.created_at.desc()).limit(100).all()
    return [_request_out(row, user.email) for row in rows]


@router.get(
    "/data-requests",
    dependencies=[Depends(require_permission("admin", "read", "admin"))],
)
def list_requests(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
    status: str | None = Query(None, max_length=16),
    limit: int = Query(200, ge=1, le=500),
):
    scope = tenant_scope_ids(user, db)
    query = db.query(DataExportRequest, User.email).join(
        User, User.id == DataExportRequest.user_id,
    ).filter(DataExportRequest.tenant_id.in_(scope))
    if status:
        query = query.filter(DataExportRequest.status == status)
    rows = query.order_by(
        DataExportRequest.created_at.desc(), DataExportRequest.id.desc()
    ).limit(limit).all()
    log_activity(
        db, user_id=user.id, action="privacy.requests.listed",
        entity="data_export_request", metadata={"count": len(rows)},
    )
    return [_request_out(row, email) for row, email in rows]


def _apply_rectification(
    db: Session, row: DataExportRequest, subject: User,
) -> Patient | None:
    changes = row.requested_changes or {}
    allowed = RECTIFIABLE_USER_FIELDS | RECTIFIABLE_PATIENT_FIELDS
    if not changes or set(changes) - allowed:
        raise HTTPException(422, "Invalid rectification fields")
    patient = _patient_for_user(db, subject)
    for key, value in changes.items():
        if key in RECTIFIABLE_USER_FIELDS:
            if key == "full_name":
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 255:
                    raise HTTPException(422, "full_name must contain 1 to 255 characters")
                subject.full_name = value.strip()
            elif key == "phone":
                if value is not None and (not isinstance(value, str) or len(value) > 40):
                    raise HTTPException(422, "phone must be at most 40 characters")
                subject.phone = value.strip() if isinstance(value, str) else None
            continue

        if patient is None:
            raise HTTPException(422, "Patient profile is required for the requested field")
        if key == "dni":
            if value is not None and (not isinstance(value, str) or len(value) > 40):
                raise HTTPException(422, "dni must be at most 40 characters")
            patient.dni = value.strip() if isinstance(value, str) else None
        elif key == "birth_date":
            if value is None:
                patient.birth_date = None
            else:
                try:
                    patient.birth_date = date.fromisoformat(value)
                except (TypeError, ValueError) as exc:
                    raise HTTPException(422, "birth_date must use YYYY-MM-DD") from exc
        elif key == "country_code":
            if value is not None and (
                not isinstance(value, str) or not re.fullmatch(r"[A-Za-z]{2}", value)
            ):
                raise HTTPException(422, "country_code must be a two-letter code")
            patient.country_code = value.upper() if value else None
        elif key == "preferred_lang":
            if value is not None and (
                not isinstance(value, str) or not re.fullmatch(r"[A-Za-z]{2,8}", value)
            ):
                raise HTTPException(422, "preferred_lang must be a 2 to 8 character language tag")
            patient.preferred_lang = value.lower() if value else None
    return patient


def _review_request(
    rid: int,
    payload: DataRequestReviewIn,
    request: Request,
    user: User,
    db: Session,
):
    row = db.query(DataExportRequest).filter(
        DataExportRequest.id == rid,
        DataExportRequest.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Privacy request not found")
    if row.user_id == user.id:
        raise HTTPException(403, "A user cannot review their own privacy request")
    if row.status == "in_review" and row.reviewed_by_user_id != user.id:
        raise HTTPException(409, "Privacy request is assigned to another reviewer")
    if row.status not in {"pending", "in_review"}:
        raise HTTPException(409, "Privacy request has already been reviewed")

    now_aware = datetime.now(timezone.utc)
    now = now_aware.replace(tzinfo=None)
    subject = db.query(User).filter(
        User.id == row.user_id,
        User.tenant_id == row.tenant_id,
    ).first()
    if not subject:
        raise HTTPException(404, "Request owner not found")

    row.reviewed_by_user_id = user.id
    row.reviewed_at = now
    row.decision_notes = payload.decision_notes.strip() if payload.decision_notes else None

    patient = _patient_for_user(db, subject)
    if payload.status == "rejected":
        row.status = "rejected"
        row.resolved_at = now
    elif row.kind == "export":
        row.status = "approved"
        row.resolved_at = None
    elif row.kind == "rectification":
        patient = _apply_rectification(db, row, subject)
        row.status = "completed"
        row.resolved_at = now
    elif row.kind == "delete":
        # Revoke access and hide the patient from normal clinic workflows.
        # Clinical, signed-consent, billing and immutable audit evidence is NOT
        # physically erased: retention/legal-hold requirements must be reviewed.
        subject.is_active = False
        subject.deleted_at = now_aware
        subject.token_version = (subject.token_version or 0) + 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == subject.id,
            RefreshToken.revoked.is_(False),
        ).update({"revoked": True}, synchronize_session=False)
        if patient:
            patient.deleted_at = now_aware
        row.status = "retained"
        row.resolved_at = now
        retention_note = (
            "Account access revoked. Clinical, consent, financial and audit records "
            "remain retained pending the clinic's applicable retention and legal-hold review."
        )
        row.decision_notes = (
            f"{row.decision_notes}\n{retention_note}".strip()
            if row.decision_notes else retention_note
        )
    else:
        raise HTTPException(422, "Unsupported privacy request kind")

    if patient:
        log_phi(
            db, user_id=user.id, patient_id=patient.id,
            action="update",
            resource="privacy_request_review", resource_id=row.id,
            tenant_id=patient.tenant_id, request=request,
        )
    else:
        log_activity(
            db, user_id=user.id, action="privacy.request.reviewed",
            entity="data_export_request", entity_id=row.id,
            metadata={"kind": row.kind, "status": row.status}, request=request,
        )
    return {
        "id": row.id,
        "kind": row.kind,
        "status": row.status,
        "decision_notes": row.decision_notes,
        "resolved_at": row.resolved_at,
    }


@router.post(
    "/data-requests/{rid}/review",
    dependencies=[Depends(require_permission("admin", "write", "admin"))],
)
def review_request(
    rid: int,
    payload: DataRequestReviewIn,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    return _review_request(rid, payload, request, user, db)


@router.post(
    "/data-requests/{rid}/resolve",
    dependencies=[Depends(require_permission("admin", "write", "admin"))],
)
def resolve_request_legacy(
    rid: int,
    request: Request,
    payload: DataRequestReviewIn | None = None,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    return _review_request(rid, payload or DataRequestReviewIn(), request, user, db)


# --- Self-service data portability ---
@router.get("/me/data-export.json")
def my_data_export(
    request: Request,
    request_id: int | None = Query(None, ge=1),
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    approved_request = None
    if request_id is not None:
        approved_request = db.query(DataExportRequest).filter(
            DataExportRequest.id == request_id,
            DataExportRequest.user_id == user.id,
            DataExportRequest.tenant_id == user.tenant_id,
            DataExportRequest.kind == "export",
            DataExportRequest.status == "approved",
        ).first()
        if not approved_request:
            raise HTTPException(404, "Approved export request not found")

    patient = _patient_for_user(db, user)
    payload: dict[str, Any] = {
        "export_version": "2.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "user": {
            "id": user.id, "email": user.email, "full_name": user.full_name,
            "phone": user.phone, "role": user.role,
            "created_at": _iso(user.created_at),
        },
        "patient": None,
        "appointments": [],
        "medical_records": [],
        "prescriptions": [],
        "record_attachments": [],
        "medical_certificates": [],
        "patient_documents": [],
        "patient_insurances": [],
        "payments": [],
        "clinic_invoices": [],
        "consent_signatures": [],
        "phi_access_history": [],
        "privacy_requests": [],
        "policy_acceptances": [],
        "file_export_notes": [
            "Binary contents are embedded for documents stored in the database.",
            "Legacy filesystem files are listed as metadata only and require a separately verified file-store export.",
            "Record attachments stored in the legacy file service are exported as metadata only; binary payloads are not included.",
        ],
    }
    if patient:
        payload["patient"] = _row_data(patient)
        appointments = db.query(Appointment).filter(
            Appointment.patient_id == patient.id,
            Appointment.tenant_id == patient.tenant_id,
        ).order_by(Appointment.starts_at, Appointment.id).all()
        payload["appointments"] = [_row_data(row) for row in appointments]
        appointment_ids = [row.id for row in appointments]

        records = db.query(MedicalRecord).filter(
            MedicalRecord.patient_id == patient.id,
        ).order_by(MedicalRecord.created_at, MedicalRecord.id).all()
        payload["medical_records"] = [_row_data(row) for row in records]
        record_ids = [row.id for row in records]
        if record_ids:
            prescriptions = db.query(Prescription).filter(
                Prescription.record_id.in_(record_ids)
            ).order_by(Prescription.id).all()
            payload["prescriptions"] = [_row_data(row) for row in prescriptions]
            attachments = db.query(Attachment).filter(
                Attachment.record_id.in_(record_ids),
                Attachment.patient_id == patient.id,
            ).order_by(Attachment.id).all()
            payload["record_attachments"] = [
                _row_data(row, exclude={"storage_path"}) | {"binary_content_included": False}
                for row in attachments
            ]

        certificates = db.query(MedicalCertificate).filter(
            MedicalCertificate.patient_id == patient.id,
        ).order_by(MedicalCertificate.created_at, MedicalCertificate.id).all()
        payload["medical_certificates"] = [_row_data(row) for row in certificates]

        documents = db.query(PatientDocument).filter(
            PatientDocument.patient_id == patient.id,
            PatientDocument.tenant_id == patient.tenant_id,
        ).order_by(PatientDocument.created_at, PatientDocument.id).all()
        payload["patient_documents"] = [
            _row_data(row, exclude={"file_data", "file_path"}) | {
                "binary_content_included": bool(row.file_data),
                "content_base64": (
                    base64.b64encode(row.file_data).decode("ascii")
                    if row.file_data else None
                ),
            }
            for row in documents
        ]

        insurance_rows = db.query(PatientInsurance).filter(
            PatientInsurance.patient_id == patient.id
        ).order_by(PatientInsurance.id).all()
        payload["patient_insurances"] = [
            _row_data(row) | {
                "provider_name": row.provider.name if row.provider else None
            }
            for row in insurance_rows
        ]

        if appointment_ids:
            payments = db.query(Payment).filter(
                Payment.appointment_id.in_(appointment_ids)
            ).order_by(Payment.id).all()
            payload["payments"] = [_row_data(row) for row in payments]

        invoices = db.query(ClinicInvoice).filter(
            ClinicInvoice.patient_id == patient.id,
            ClinicInvoice.tenant_id == patient.tenant_id,
        ).order_by(ClinicInvoice.created_at, ClinicInvoice.id).all()
        invoice_ids = [row.id for row in invoices]
        payload["clinic_invoices"] = []
        if invoice_ids:
            items = db.query(ClinicInvoiceItem).filter(
                ClinicInvoiceItem.invoice_id.in_(invoice_ids)
            ).order_by(ClinicInvoiceItem.id).all()
            invoice_payments = db.query(ClinicInvoicePayment).filter(
                ClinicInvoicePayment.invoice_id.in_(invoice_ids)
            ).order_by(ClinicInvoicePayment.id).all()
            claims = db.query(InsuranceClaim).filter(
                InsuranceClaim.invoice_id.in_(invoice_ids),
                InsuranceClaim.tenant_id == patient.tenant_id,
            ).order_by(InsuranceClaim.id).all()
            items_by_invoice: dict[int, list] = {}
            payments_by_invoice: dict[int, list] = {}
            claims_by_invoice: dict[int, list] = {}
            for item in items:
                items_by_invoice.setdefault(item.invoice_id, []).append(_row_data(item))
            for item in invoice_payments:
                payments_by_invoice.setdefault(item.invoice_id, []).append(_row_data(item))
            for item in claims:
                claims_by_invoice.setdefault(item.invoice_id, []).append(_row_data(item))
            payload["clinic_invoices"] = [
                _row_data(invoice) | {
                    "items": items_by_invoice.get(invoice.id, []),
                    "payments": payments_by_invoice.get(invoice.id, []),
                    "insurance_claims": claims_by_invoice.get(invoice.id, []),
                }
                for invoice in invoices
            ]

        signatures = db.query(ConsentSignature).filter(
            ConsentSignature.patient_id == patient.id
        ).order_by(ConsentSignature.signed_at, ConsentSignature.id).all()
        payload["consent_signatures"] = [_row_data(row) for row in signatures]
        logs = db.query(PHIAccessLog).filter(
            PHIAccessLog.patient_id == patient.id,
            PHIAccessLog.tenant_id == patient.tenant_id,
        ).order_by(PHIAccessLog.created_at, PHIAccessLog.id).all()
        payload["phi_access_history"] = [
            {"action": row.action, "resource": row.resource,
             "resource_id": row.resource_id, "purpose": row.purpose,
             "created_at": _iso(row.created_at)}
            for row in logs
        ]

    acceptances = db.query(PolicyAcceptance).filter(
        PolicyAcceptance.user_id == user.id
    ).order_by(PolicyAcceptance.accepted_at, PolicyAcceptance.id).all()
    payload["policy_acceptances"] = [
        {
            "policy_id": item.policy_id,
            "policy_kind": item.policy.kind if item.policy else None,
            "policy_version": item.policy.version if item.policy else None,
            "accepted_at": _iso(item.accepted_at),
        }
        for item in acceptances
    ]

    requests = db.query(DataExportRequest).filter(
        DataExportRequest.user_id == user.id,
        DataExportRequest.tenant_id == user.tenant_id,
    ).order_by(DataExportRequest.created_at, DataExportRequest.id).all()
    export_completed_at = datetime.now(timezone.utc).replace(tzinfo=None) if approved_request else None
    if approved_request:
        approved_request.status = "completed"
        approved_request.resolved_at = export_completed_at
    payload["privacy_requests"] = [
        {
            "id": row.id,
            "kind": row.kind,
            "status": "completed" if approved_request and row.id == approved_request.id else row.status,
            "created_at": _iso(row.created_at),
            "reviewed_at": _iso(row.reviewed_at),
            "resolved_at": _iso(export_completed_at if approved_request and row.id == approved_request.id else row.resolved_at),
        }
        for row in requests
    ]
    if patient:
        log_phi(
            db, user_id=user.id, patient_id=patient.id, action="export",
            resource="patient_data_export", resource_id=request_id,
            tenant_id=patient.tenant_id, request=request,
        )
    else:
        log_activity(
            db, user_id=user.id, action="privacy.data.exported",
            entity="user", entity_id=user.id, request=request,
        )
    body = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    return Response(
        body,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="my-data-{user.id}.json"',
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


# --- Configurable retention (review-only; no automatic deletion) ---
class RetentionPolicyIn(BaseModel):
    retention_days: int = Field(ge=1, le=36500)
    enabled: bool = False
    legal_hold: bool = False
    notes: str | None = Field(default=None, max_length=2000)


def _retention_count(db: Session, tenant_id: int, category: str, cutoff: datetime) -> int:
    if category == "appointments":
        return db.query(Appointment).join(
            Patient, Patient.id == Appointment.patient_id
        ).filter(
            Appointment.tenant_id == tenant_id,
            Patient.tenant_id == tenant_id,
            Appointment.starts_at < cutoff,
        ).count()
    if category == "medical_records":
        return db.query(MedicalRecord).join(
            Patient, Patient.id == MedicalRecord.patient_id
        ).filter(
            Patient.tenant_id == tenant_id,
            MedicalRecord.created_at < cutoff,
        ).count()
    if category == "patient_documents":
        return db.query(PatientDocument).filter(
            PatientDocument.tenant_id == tenant_id,
            PatientDocument.created_at < cutoff,
        ).count()
    if category == "consent_signatures":
        return db.query(ConsentSignature).join(
            Patient, Patient.id == ConsentSignature.patient_id
        ).filter(
            Patient.tenant_id == tenant_id,
            ConsentSignature.signed_at < cutoff,
        ).count()
    if category == "audit_logs":
        return db.query(PHIAccessLog).filter(
            PHIAccessLog.tenant_id == tenant_id,
            PHIAccessLog.created_at < cutoff,
        ).count()
    if category == "billing_records":
        return db.query(ClinicInvoice).filter(
            ClinicInvoice.tenant_id == tenant_id,
            ClinicInvoice.created_at < cutoff,
        ).count()
    raise HTTPException(404, "Unknown retention category")


@router.get(
    "/retention-policies",
    dependencies=[Depends(require_permission("admin", "read", "admin"))],
)
def list_retention_policies(
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    rows = db.query(DataRetentionPolicy).filter(
        DataRetentionPolicy.tenant_id.in_(tenant_scope_ids(user, db))
    ).order_by(DataRetentionPolicy.category).all()
    log_activity(
        db, user_id=user.id, action="privacy.retention_policies.listed",
        entity="data_retention_policy", metadata={"count": len(rows)},
    )
    return [
        {"id": row.id, "category": row.category, "retention_days": row.retention_days,
         "enabled": row.enabled, "legal_hold": row.legal_hold, "notes": row.notes,
         "updated_at": row.updated_at, "enforcement_mode": "manual_review_only"}
        for row in rows
    ]


@router.put(
    "/retention-policies/{category}",
    dependencies=[Depends(require_permission("admin", "write", "admin"))],
)
def upsert_retention_policy(
    category: str,
    payload: RetentionPolicyIn,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    if category not in RETENTION_CATEGORIES:
        raise HTTPException(404, "Unknown retention category")
    if not user.tenant_id:
        raise HTTPException(403, "Clinic membership required")
    row = db.query(DataRetentionPolicy).filter(
        DataRetentionPolicy.tenant_id == user.tenant_id,
        DataRetentionPolicy.category == category,
    ).first()
    if row is None:
        row = DataRetentionPolicy(
            tenant_id=user.tenant_id,
            category=category,
            created_by_user_id=user.id,
        )
        db.add(row)
    row.retention_days = payload.retention_days
    row.enabled = payload.enabled
    row.legal_hold = payload.legal_hold
    row.notes = payload.notes.strip() if payload.notes else None
    row.updated_by_user_id = user.id
    db.flush()
    log_activity(
        db, user_id=user.id, action="privacy.retention_policy.updated",
        entity="data_retention_policy", entity_id=row.id,
        metadata={
            "category": category, "retention_days": row.retention_days,
            "enabled": row.enabled, "legal_hold": row.legal_hold,
        },
        request=request,
    )
    return {
        "id": row.id, "category": row.category, "retention_days": row.retention_days,
        "enabled": row.enabled, "legal_hold": row.legal_hold,
        "enforcement_mode": "manual_review_only",
        "detail": "Policy saved. No records were deleted or modified.",
    }


@router.post(
    "/retention-policies/{category}/preview",
    dependencies=[Depends(require_permission("admin", "read", "admin"))],
)
def preview_retention_policy(
    category: str,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    if category not in RETENTION_CATEGORIES:
        raise HTTPException(404, "Unknown retention category")
    policy = db.query(DataRetentionPolicy).filter(
        DataRetentionPolicy.tenant_id == user.tenant_id,
        DataRetentionPolicy.category == category,
    ).first()
    if not policy:
        raise HTTPException(404, "Retention policy not configured")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    cutoff = now - timedelta(days=policy.retention_days)
    count = _retention_count(db, user.tenant_id, category, cutoff) if policy.enabled else 0
    log_activity(
        db, user_id=user.id, action="privacy.retention_preview.created",
        entity="data_retention_policy", entity_id=policy.id,
        metadata={"category": category, "candidate_count": count, "legal_hold": policy.legal_hold},
    )
    return {
        "category": category,
        "enabled": policy.enabled,
        "legal_hold": policy.legal_hold,
        "blocked_by_legal_hold": policy.legal_hold,
        "retention_days": policy.retention_days,
        "cutoff": cutoff,
        "candidate_count": count,
        "deletion_performed": False,
        "enforcement_mode": "manual_review_only",
        "detail": (
            "Legal hold blocks disposal; candidates require documented review."
            if policy.legal_hold else
            "This is a preview only. No automatic or immediate deletion occurs."
        ),
    }


@router.post(
    "/data-requests/{rid}/start-review",
    dependencies=[Depends(require_permission("admin", "write", "admin"))],
)
def start_review_request(
    rid: int,
    request: Request,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Atomically claim a pending request for review within the active clinic."""
    block_superadmin_phi(user)
    row = db.query(DataExportRequest).filter(
        DataExportRequest.id == rid,
        DataExportRequest.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not row:
        raise HTTPException(404, "Privacy request not found")
    if row.user_id == user.id:
        raise HTTPException(403, "A user cannot review their own privacy request")
    if row.status == "in_review":
        if row.reviewed_by_user_id != user.id:
            raise HTTPException(409, "Privacy request is assigned to another reviewer")
        return {"id": row.id, "kind": row.kind, "status": row.status, "reviewed_at": row.reviewed_at}
    if row.status != "pending":
        raise HTTPException(409, "Only pending privacy requests can enter review")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    row.status = "in_review"
    row.reviewed_by_user_id = user.id
    row.reviewed_at = now
    log_activity(
        db, user_id=user.id, action="privacy.request.review_started",
        entity="data_export_request", entity_id=row.id,
        metadata={"kind": row.kind}, request=request,
    )
    return {"id": row.id, "kind": row.kind, "status": row.status, "reviewed_at": row.reviewed_at}
