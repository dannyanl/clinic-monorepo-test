from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Attachment, MedicalRecord, Patient, User
from app.schemas import AttachmentOut
from app.services.storage_service import open_for_download, save_upload

router = APIRouter()

_ALLOWED_MIMES = {
    "application/pdf",
    "image/jpeg", "image/png", "image/webp",
    "application/msword",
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


def _assert_staff_patient_scope(user: User, patient: Patient, db: Session) -> None:
    if user.role == "patient":
        return
    if patient.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")


@router.post("/upload", response_model=AttachmentOut, status_code=201,
             dependencies=[Depends(require_permission("medical_records", "write",
                             "doctor", "admin", "receptionist"))])
async def upload(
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
    _assert_staff_patient_scope(user, patient, db)
    if file.content_type not in _ALLOWED_MIMES:
        raise HTTPException(415, f"File type '{file.content_type}' is not allowed.")
    if record_id is not None:
        record = db.query(MedicalRecord).filter(
            MedicalRecord.id == record_id,
            MedicalRecord.patient_id == patient_id,
        ).first()
        if not record:
            raise HTTPException(404, "Medical record not found for this patient")

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    total = 0
    CHUNK = 1024 * 1024
    while chunk := await file.read(CHUNK):
        total += len(chunk)
        if total > max_bytes:
            await file.close()
            raise HTTPException(413, f"Max upload size is {settings.MAX_UPLOAD_MB}MB")
    if total == 0:
        await file.close()
        raise HTTPException(400, "Uploaded file is empty")

    file.file.seek(0)
    header = file.file.read(16)
    file.file.seek(0)
    if not _valid_file_signature(file.content_type, header):
        await file.close()
        raise HTTPException(415, "File content does not match its declared type")

    storage_path, size = save_upload(file, subdir=f"patient_{patient_id}")
    await file.close()
    att = Attachment(
        patient_id=patient_id, record_id=record_id,
        filename=file.filename or "file", content_type=file.content_type,
        size_bytes=size, storage_path=storage_path, uploaded_by_id=user.id,
    )
    db.add(att); db.commit(); db.refresh(att)
    log_phi(
        db, user_id=user.id, patient_id=patient_id, action="edit",
        resource="attachment_upload", resource_id=att.id,
        tenant_id=patient.tenant_id,
    )
    return att


@router.get("/{att_id}/download",
           dependencies=[Depends(require_permission("medical_records", "read",
                           "doctor", "admin", "receptionist", "patient"))])
def download(att_id: int, request: Request, db: Session = Depends(get_db),
             user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    att = db.get(Attachment, att_id)
    if not att:
        raise HTTPException(404, "Not found")
    patient = db.get(Patient, att.patient_id)
    if user.role == "patient":
        own = patient and patient.user_id == user.id
        if not own:
            raise HTTPException(403, "Forbidden")
    elif patient is None or patient.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    log_phi(
        db, user_id=user.id, patient_id=att.patient_id, action="download",
        resource="attachment", resource_id=att.id,
        tenant_id=patient.tenant_id, request=request,
    )
    p = open_for_download(att.storage_path)
    return FileResponse(p, filename=att.filename, media_type=att.content_type or "application/octet-stream")


@router.get("/patient/{patient_id}", response_model=list[AttachmentOut],
           dependencies=[Depends(require_permission("medical_records", "read",
                           "doctor", "admin", "receptionist", "patient"))])
def list_patient_files(patient_id: int, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    patient = db.get(Patient, patient_id)
    if user.role == "patient":
        own = patient and patient.user_id == user.id
        if not own:
            raise HTTPException(403, "Forbidden")
    elif patient is None or patient.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    rows = db.query(Attachment).filter(Attachment.patient_id == patient_id)\
        .order_by(Attachment.created_at.desc()).all()
    log_phi(
        db, user_id=user.id, patient_id=patient_id, action="view",
        resource="attachment_list", tenant_id=patient.tenant_id,
        request=request,
    )
    return rows
