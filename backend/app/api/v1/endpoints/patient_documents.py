"""Patient-uploaded medical history documents with bounded, tenant-scoped storage."""
import os
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session, defer

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, PatientDocument, User
from app.services.storage_service import (
    _reject_symlink_components, delete_stored_file, read_stored_file, save_bytes,
)
from app.services.medical_file_validation import validate_medical_upload

router = APIRouter()

_ALLOWED_MIME = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
_CHUNK_SIZE = 1024 * 1024


class DocumentOut(BaseModel):
    id: int
    patient_id: int
    appointment_id: int | None = None
    title: str
    description: str | None = None
    file_name: str
    file_size: int | None = None
    mime_type: str | None = None
    document_date: str | None = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)


def _patient_for_request(
    user: User, patient_id: int, db: Session, *, action: str = "read"
) -> Patient:
    if user.role == "superadmin":
        block_superadmin_phi(user)

    if user.role == "patient":
        patient = db.query(Patient).filter(
            Patient.id == patient_id,
            Patient.user_id == user.id,
            Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
            Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
        ).first()
        if not patient:
            raise HTTPException(403, "Access denied")
        return patient

    require_permission(
        "medical_records", action, "admin", "doctor"
    )(user, db)
    patient = db.query(Patient).filter(
        Patient.id == patient_id,
        Patient.tenant_id.in_(tenant_scope_ids(user, db)),
        Patient.deleted_at.is_(None),
        Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
    ).first()
    if not patient:
        raise HTTPException(404, "Patient not found")

    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id,
            Doctor.tenant_id == user.tenant_id,
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        has_record = (
            db.query(MedicalRecord.id)
            .join(Doctor, MedicalRecord.doctor_id == Doctor.id)
            .filter(
                MedicalRecord.patient_id == patient.id,
                MedicalRecord.doctor_id == doctor.id,
                Doctor.tenant_id == patient.tenant_id,
            )
            .first()
        )
        if not has_record:
            raise HTTPException(403, "Access denied to this patient's documents")
    return patient


def _safe_document_directory(patient_id: int) -> Path:
    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = root / "patient_docs" / str(patient_id)
    _reject_symlink_components(candidate, root)
    try:
        candidate.resolve().relative_to(root)
    except ValueError as exc:
        raise ValueError("Document directory escapes upload root") from exc
    candidate.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(candidate, root)
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Document directory escapes upload root") from exc
    return resolved


def _safe_upload_name(filename: str | None) -> str:
    # Strip both POSIX and Windows path components; never persist a client path.
    name = (filename or "document").replace("\\", "/").split("/")[-1].strip()
    if not name or name in {".", ".."}:
        name = "document"
    return name[:255]


def _remove_stored_file(path: str) -> None:
    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = Path(os.path.abspath(path))
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Document path escapes upload directory") from exc
    _reject_symlink_components(candidate, root)
    if candidate.is_file():
        candidate.unlink()


@router.post("", status_code=201)
async def upload_document(
    request: Request,
    patient_id: int = Form(...),
    title: str = Form(...),
    appointment_id: int | None = Form(None),
    description: str | None = Form(None),
    document_date: str | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)

    title = title.strip()
    if not title or len(title) > 255:
        raise HTTPException(422, "Title must contain between 1 and 255 characters")
    if description is not None and len(description) > 10000:
        raise HTTPException(422, "Description is too long")

    doc_dt = None
    if document_date:
        try:
            doc_dt = datetime.fromisoformat(document_date)
        except ValueError as exc:
            raise HTTPException(422, "Invalid document_date") from exc

    patient = _patient_for_request(user, patient_id, db, action="write")
    appointment = None
    if appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == appointment_id,
            Appointment.patient_id == patient.id,
            Appointment.tenant_id == patient.tenant_id,
            Appointment.deleted_at.is_(None),
        ).first()
        if not appointment:
            raise HTTPException(404, "Appointment not found for this patient")

    mime_type = file.content_type or ""
    if mime_type not in _ALLOWED_MIME:
        raise HTTPException(415, "File type is not allowed")

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    total = 0
    content = bytearray()
    stored_path = None

    try:
        while chunk := await file.read(_CHUNK_SIZE):
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(
                    413, f"File exceeds {settings.MAX_UPLOAD_MB} MB limit"
                )
            content.extend(chunk)

        if total == 0:
            raise HTTPException(400, "Uploaded file is empty")
        payload = bytes(content)
        if not validate_medical_upload(file.filename, mime_type, payload):
            raise HTTPException(415, "File extension, media type, or file structure is invalid")

        stored_path, stored_size = save_bytes(
            payload,
            subdir=f"tenant_{patient.tenant_id}/patient_{patient.id}/documents",
            filename=file.filename,
            content_type=mime_type,
        )
        doc = PatientDocument(
            patient_id=patient.id,
            appointment_id=appointment.id if appointment else None,
            tenant_id=patient.tenant_id,
            uploaded_by_user_id=user.id,
            title=title,
            description=description.strip() if description else None,
            file_path=stored_path,
            file_data=None,
            storage_backend="s3" if stored_path.startswith("s3://") else "filesystem",
            file_name=_safe_upload_name(file.filename),
            file_size=stored_size,
            mime_type=mime_type,
            document_date=doc_dt,
        )
        db.add(doc)
        db.flush()
        # Persist the document metadata and PHI audit event in one DB transaction.
        log_phi(
            db, user_id=user.id, patient_id=patient.id, action="edit",
            resource="patient_document_upload", resource_id=doc.id,
            tenant_id=patient.tenant_id, request=request,
        )
        return {"id": doc.id, "patient_id": doc.patient_id, "appointment_id": doc.appointment_id,
                "title": doc.title, "file_name": doc.file_name}
    except HTTPException:
        db.rollback()
        if stored_path:
            try:
                delete_stored_file(stored_path)
            except Exception:
                pass
        raise
    except (OSError, RuntimeError) as exc:
        db.rollback()
        if stored_path:
            try:
                delete_stored_file(stored_path)
            except Exception:
                pass
        raise HTTPException(503, "Document storage is temporarily unavailable") from exc
    except Exception:
        db.rollback()
        if stored_path:
            try:
                delete_stored_file(stored_path)
            except Exception:
                pass
        raise
    finally:
        await file.close()


@router.get("/patient/{patient_id}", response_model=list[DocumentOut])
def list_documents(
    patient_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    patient = _patient_for_request(user, patient_id, db)
    docs = (
        db.query(PatientDocument)
        .filter(
            PatientDocument.patient_id == patient.id,
            PatientDocument.tenant_id == patient.tenant_id,
        )
        # Do not load potentially large BYTEA payloads when listing metadata.
        .options(defer(PatientDocument.file_data))
        .order_by(PatientDocument.created_at.desc(), PatientDocument.id.desc())
        .all()
    )
    log_phi(
        db, user_id=user.id, patient_id=patient.id, action="view",
        resource="patient_document_list", tenant_id=patient.tenant_id,
        request=request,
    )
    return [
        DocumentOut(
            id=doc.id,
            patient_id=doc.patient_id,
            appointment_id=doc.appointment_id,
            title=doc.title,
            description=doc.description,
            file_name=doc.file_name,
            file_size=doc.file_size,
            mime_type=doc.mime_type,
            document_date=doc.document_date.isoformat() if doc.document_date else None,
            created_at=doc.created_at.isoformat(),
        )
        for doc in docs
    ]


@router.get("/{doc_id}/download")
def download_document(
    doc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    doc = db.get(PatientDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    patient = db.query(Patient).filter(
        Patient.id == doc.patient_id,
        Patient.tenant_id == doc.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not patient:
        raise HTTPException(404, "Document not found")
    _patient_for_request(user, patient.id, db, action="read")

    log_phi(
        db, user_id=user.id, patient_id=patient.id, action="download",
        resource="patient_document", resource_id=doc.id,
        tenant_id=patient.tenant_id, request=request,
    )
    headers = {
        "Content-Disposition": f'attachment; filename="{_safe_upload_name(doc.file_name)}"',
        "Cache-Control": "no-store",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    # Database bytes are canonical and survive Render instance replacement/redeploys.
    if doc.file_data is not None:
        return Response(
            content=doc.file_data,
            media_type=doc.mime_type or "application/octet-stream",
            headers=headers,
        )
    # Supports both new private-object files and legacy local filesystem rows.
    try:
        payload = read_stored_file(doc.file_path)
    except (FileNotFoundError, PermissionError, ValueError):
        raise HTTPException(404, "Document file not found")
    except (OSError, RuntimeError):
        raise HTTPException(503, "Document storage is temporarily unavailable")
    return Response(
        content=payload,
        media_type=doc.mime_type or "application/octet-stream",
        headers={
            **headers,
            "Content-Disposition": f'attachment; filename="{_safe_upload_name(doc.file_name)}"',
        },
    )


@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    doc = db.get(PatientDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    patient = db.query(Patient).filter(
        Patient.id == doc.patient_id,
        Patient.tenant_id == doc.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not patient:
        raise HTTPException(404, "Document not found")

    if user.role == "patient":
        if patient.user_id != user.id or patient.tenant_id != user.tenant_id:
            raise HTTPException(403, "Cannot delete this document")
    else:
        # Deletion is restricted to clinic admins; doctors/receptionists may
        # view/upload only when their clinic role grants those permissions.
        require_permission("medical_records", "delete", "admin")(user, db)
        if doc.tenant_id not in tenant_scope_ids(user, db):
            raise HTTPException(403, "Access denied")

    # Keep a durable PHI audit event even if the subsequent file cleanup fails.
    log_phi(
        db, user_id=user.id, patient_id=patient.id, action="delete",
        resource="patient_document", resource_id=doc.id,
        tenant_id=patient.tenant_id, request=request,
    )
    stored_path = doc.file_path
    legacy_filesystem_storage = doc.storage_backend != "database" or doc.file_data is None
    db.delete(doc)
    db.commit()

    if legacy_filesystem_storage:
        try:
            delete_stored_file(stored_path)
        except (OSError, ValueError, RuntimeError):
            # The database record is already gone; cleanup failure is an orphan
            # legacy file to reconcile, not a reason to restore a deleted PHI record.
            pass
