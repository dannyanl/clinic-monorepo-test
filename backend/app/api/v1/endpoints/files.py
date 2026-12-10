from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Attachment, Patient, User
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
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(404, "Patient not found")
    _assert_staff_patient_scope(user, patient, db)
    if file.content_type and file.content_type not in _ALLOWED_MIMES:
        raise HTTPException(415, f"File type '{file.content_type}' is not allowed.")

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    total = 0
    CHUNK = 1024 * 1024
    while chunk := await file.read(CHUNK):
        total += len(chunk)
        if total > max_bytes:
            await file.close()
            raise HTTPException(413, f"Max upload size is {settings.MAX_UPLOAD_MB}MB")
    await file.close()

    file.file.seek(0)
    storage_path, size = save_upload(file, subdir=f"patient_{patient_id}")
    att = Attachment(
        patient_id=patient_id, record_id=record_id,
        filename=file.filename or "file", content_type=file.content_type,
        size_bytes=size, storage_path=storage_path, uploaded_by_id=user.id,
    )
    db.add(att); db.commit(); db.refresh(att)
    return att


@router.get("/{att_id}/download",
           dependencies=[Depends(require_permission("medical_records", "read",
                           "doctor", "admin", "receptionist", "patient"))])
def download(att_id: int, db: Session = Depends(get_db),
             user: User = Depends(get_current_active_user)):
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
    p = open_for_download(att.storage_path)
    return FileResponse(p, filename=att.filename, media_type=att.content_type or "application/octet-stream")


@router.get("/patient/{patient_id}", response_model=list[AttachmentOut],
           dependencies=[Depends(require_permission("medical_records", "read",
                           "doctor", "admin", "receptionist", "patient"))])
def list_patient_files(patient_id: int, db: Session = Depends(get_db),
                       user: User = Depends(get_current_active_user)):
    patient = db.get(Patient, patient_id)
    if user.role == "patient":
        own = patient and patient.user_id == user.id
        if not own:
            raise HTTPException(403, "Forbidden")
    elif patient is None or patient.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    return db.query(Attachment).filter(Attachment.patient_id == patient_id)\
        .order_by(Attachment.created_at.desc()).all()
