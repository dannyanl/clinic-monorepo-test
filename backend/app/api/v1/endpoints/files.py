from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Attachment, Doctor, MedicalRecord, Patient, User
from app.schemas import AttachmentOut
from app.services.storage_service import open_for_download, save_upload
from app.services.medical_file_validation import validate_medical_upload

router = APIRouter()

_ALLOWED_MIMES = {
    "application/pdf",
    "image/jpeg", "image/png", "image/webp",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
}


def _valid_file_signature(mime_type: str, header: bytes) -> bool:
    if mime_type == "application/pdf":
        return header.startswith(b"%PDF-")
    if mime_type == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")
    if mime_type == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if mime_type == "image/webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if mime_type == "application/msword":
        return header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return header.startswith(b"PK\x03\x04")
    if mime_type == "text/plain":
        return b"\x00" not in header
    return False


def _doctor_for_user(user: User, db: Session) -> Doctor:
    doctor = db.query(Doctor).filter(
        Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
    ).first()
    if not doctor:
        raise HTTPException(403, "Doctor profile required")
    return doctor


def _authorize_patient(user: User, patient: Patient, db: Session, action: str,
                       *, record_id: int | None = None) -> None:
    if (patient.deleted_at is not None or not patient.user
            or patient.user.deleted_at is not None
            or patient.user.tenant_id != patient.tenant_id):
        raise HTTPException(404, "Patient not found")
    if user.role == "superadmin":
        block_superadmin_phi(user)
    if user.role == "patient":
        if patient.user_id != user.id or patient.tenant_id != user.tenant_id:
            raise HTTPException(403, "Access denied")
        if action == "write":
            require_permission("medical_records", "write", "patient")(user, db)
        else:
            require_permission("medical_records", "read", "patient")(user, db)
        return

    require_permission(
        "medical_records", action, "admin", "doctor", "receptionist"
    )(user, db)
    if patient.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")

    if user.role == "doctor":
        doctor = _doctor_for_user(user, db)
        if record_id is None:
            raise HTTPException(403, "Doctors must access attachments through their own medical records")
        record = db.query(MedicalRecord).filter(
            MedicalRecord.id == record_id,
            MedicalRecord.patient_id == patient.id,
            MedicalRecord.doctor_id == doctor.id,
        ).first()
        if not record:
            raise HTTPException(403, "Access denied to this medical record")


def _safe_attachment_name(filename: str | None) -> str:
    name = (filename or "file").replace("\\", "/").split("/")[-1].strip()
    return (name or "file")[:255]


def _validate_record_link(db: Session, patient: Patient, record_id: int | None) -> None:
    if record_id is None:
        return
    record = (
        db.query(MedicalRecord)
        .join(Doctor, MedicalRecord.doctor_id == Doctor.id)
        .filter(
            MedicalRecord.id == record_id,
            MedicalRecord.patient_id == patient.id,
            Doctor.tenant_id == patient.tenant_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(404, "Medical record not found for this patient")


def _attachment_patient(db: Session, att: Attachment) -> Patient:
    patient = db.get(Patient, att.patient_id)
    if not patient:
        raise HTTPException(404, "Attachment not found")
    if att.record_id is not None:
        record = (
            db.query(MedicalRecord)
            .join(Doctor, MedicalRecord.doctor_id == Doctor.id)
            .filter(
                MedicalRecord.id == att.record_id,
                MedicalRecord.patient_id == patient.id,
                Doctor.tenant_id == patient.tenant_id,
            )
            .first()
        )
        if not record:
            raise HTTPException(404, "Attachment not found")
    return patient


@router.post("/upload", response_model=AttachmentOut, status_code=201)
async def upload(
    request: Request,
    file: UploadFile = File(...),
    patient_id: int = Form(...),
    record_id: int | None = Form(None),
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    block_superadmin_phi(user)
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    _authorize_patient(user, patient, db, "write", record_id=record_id)
    # A supplied record reference must belong to this exact patient and clinic
    # for every role, not only for doctors.
    _validate_record_link(db, patient, record_id)

    mime_type = file.content_type or ""
    if mime_type not in _ALLOWED_MIMES:
        raise HTTPException(415, "File type is not allowed")

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    total = 0
    try:
        while chunk := await file.read(1024 * 1024):
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(413, f"Max upload size is {settings.MAX_UPLOAD_MB}MB")
        if total == 0:
            raise HTTPException(400, "Uploaded file is empty")
        await file.seek(0)\n        content = await file.read()\n        if not validate_medical_upload(file.filename, mime_type, content):\n            raise HTTPException(415, "File extension, media type, or file structure is invalid")\n        await file.seek(0)\n        storage_path, size = save_upload(file, subdir=f"patient_{patient_id}")
    except HTTPException:
        raise
    except OSError as exc:
        raise HTTPException(503, "File storage is temporarily unavailable") from exc
    finally:
        await file.close()

    att = Attachment(
        patient_id=patient_id, record_id=record_id,
        filename=_safe_attachment_name(file.filename),
        content_type=mime_type, size_bytes=size,
        storage_path=storage_path, uploaded_by_id=user.id,
    )
    try:
        db.add(att)
        db.flush()
        # Refresh before log_phi commits; no fallible DB work should follow
        # the commit, otherwise cleanup could remove a file for a committed row.
        db.refresh(att)
        log_phi(
            db, user_id=user.id, patient_id=patient_id, action="edit",
            resource="attachment_upload", resource_id=att.id,
            tenant_id=patient.tenant_id, request=request,
        )
    except Exception:
        db.rollback()
        try:
            Path(storage_path).unlink(missing_ok=True)
        except OSError:
            pass
        raise

    return att


@router.get("/{att_id}/download")
def download(att_id: int, request: Request, db: Session = Depends(get_db),
             user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    att = db.get(Attachment, att_id)
    if not att:
        raise HTTPException(404, "Attachment not found")
    patient = _attachment_patient(db, att)
    _authorize_patient(
        user, patient, db, "read",
        record_id=att.record_id if user.role == "doctor" else None,
    )
    try:
        path = open_for_download(att.storage_path)
    except (FileNotFoundError, PermissionError, ValueError):
        raise HTTPException(404, "Attachment file not found")
    log_phi(
        db, user_id=user.id, patient_id=att.patient_id, action="download",
        resource="attachment", resource_id=att.id,
        tenant_id=patient.tenant_id, request=request,
    )
    return FileResponse(
        path, filename=_safe_attachment_name(att.filename),
        media_type=att.content_type or "application/octet-stream",
        content_disposition_type="attachment",
        headers={"Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/patient/{patient_id}", response_model=list[AttachmentOut])
def list_patient_files(patient_id: int, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    patient = db.get(Patient, patient_id)
    if (not patient or patient.deleted_at is not None or not patient.user
            or patient.user.deleted_at is not None
            or patient.user.tenant_id != patient.tenant_id):
        raise HTTPException(404, "Patient not found")

    if user.role == "doctor":
        doctor = _doctor_for_user(user, db)
        require_permission("medical_records", "read", "doctor")(user, db)
        if patient.tenant_id not in tenant_scope_ids(user, db):
            raise HTTPException(403, "Access denied: wrong clinic")
        rows = (
            db.query(Attachment)
            .join(MedicalRecord, Attachment.record_id == MedicalRecord.id)
            .join(Doctor, MedicalRecord.doctor_id == Doctor.id)
            .filter(
                Attachment.patient_id == patient_id,
                MedicalRecord.patient_id == patient_id,
                MedicalRecord.doctor_id == doctor.id,
                Doctor.tenant_id == patient.tenant_id,
            )
            .order_by(Attachment.created_at.desc()).all()
        )
    else:
        _authorize_patient(user, patient, db, "read")
        rows = db.query(Attachment).filter(
            Attachment.patient_id == patient_id
        ).order_by(Attachment.created_at.desc()).all()

    log_phi(
        db, user_id=user.id, patient_id=patient_id, action="view",
        resource="attachment_list", tenant_id=patient.tenant_id,
        request=request,
    )
    return rows
