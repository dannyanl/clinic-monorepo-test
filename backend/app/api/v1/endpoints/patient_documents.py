"""Patient-uploaded medical history documents."""
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.audit import log_activity
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Patient, PatientDocument, User

router = APIRouter()

ALLOWED_MIME = {
    "application/pdf", "image/jpeg", "image/png", "image/webp",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class DocumentOut(BaseModel):
    id: int
    patient_id: int
    title: str
    description: str | None = None
    file_name: str
    file_size: int | None = None
    mime_type: str | None = None
    document_date: str | None = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)


def _patient_for_user(user: User, db: Session) -> Patient:
    if user.role == "patient":
        p = db.query(Patient).filter(Patient.user_id == user.id).first()
        if not p:
            raise HTTPException(404, "Patient profile not found")
        return p
    return None


@router.post("", status_code=201)
async def upload_document(
    patient_id: int = Form(...),
    title: str = Form(...),
    description: str = Form(None),
    document_date: str = Form(None),
    file: UploadFile = File(...),
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    # Patient documents contain PHI; platform superadmins must never access them.
    block_superadmin_phi(user)
    # Verify access: patient can only upload for themselves
    if user.role == "patient":
        p = db.query(Patient).filter(Patient.user_id == user.id, Patient.id == patient_id).first()
        if not p:
            raise HTTPException(403, "Cannot upload for another patient")
    else:
        # Staff / doctor / admin
        require_permission("medical_records", "write", "admin", "doctor", "receptionist")(user, db)
        p = db.query(Patient).filter(
            Patient.id == patient_id, Patient.tenant_id.in_(tenant_scope_ids(user, db))
        ).first()
        if not p:
            raise HTTPException(404, "Patient not found")

    if file.content_type not in ALLOWED_MIME:
        raise HTTPException(415, f"Unsupported file type: {file.content_type}")

    content = await file.read()
    size = len(content)
    if size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.MAX_UPLOAD_MB} MB limit")

    # Save file
    ext = os.path.splitext(file.filename or "file")[1]
    slug = uuid.uuid4().hex
    save_dir = os.path.join(settings.UPLOAD_DIR, "patient_docs", str(patient_id))
    os.makedirs(save_dir, exist_ok=True)
    save_path = os.path.join(save_dir, f"{slug}{ext}")
    with open(save_path, "wb") as f:
        f.write(content)

    doc_dt = None
    if document_date:
        try:
            doc_dt = datetime.fromisoformat(document_date)
        except ValueError as exc:
            raise HTTPException(400, "Invalid document_date") from exc

    doc = PatientDocument(
        patient_id=patient_id,
        tenant_id=p.tenant_id or user.tenant_id,
        uploaded_by_user_id=user.id,
        title=title,
        description=description,
        file_path=save_path,
        file_name=file.filename or f"{slug}{ext}",
        file_size=size,
        mime_type=file.content_type,
        document_date=doc_dt,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    log_activity(db, user_id=user.id, action="patient_doc.upload",
                 entity="patient_document", entity_id=doc.id,
                 metadata={"patient_id": patient_id, "title": title}, request=request)

    return {"id": doc.id, "title": doc.title, "file_name": doc.file_name}


@router.get("/patient/{patient_id}", response_model=list[DocumentOut])
def list_documents(
    patient_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    if user.role == "patient":
        p = db.query(Patient).filter(Patient.user_id == user.id, Patient.id == patient_id).first()
        if not p:
            raise HTTPException(403, "Access denied")
    else:
        require_permission("medical_records", "read", "admin", "doctor", "receptionist")(user, db)
        p = db.query(Patient).filter(
            Patient.id == patient_id, Patient.tenant_id.in_(tenant_scope_ids(user, db))
        ).first()
        if not p:
            raise HTTPException(404, "Patient not found")

    docs = (
        db.query(PatientDocument)
        .filter(
            PatientDocument.patient_id == patient_id,
            PatientDocument.tenant_id == p.tenant_id,
        )
        .order_by(PatientDocument.created_at.desc())
        .all()
    )
    try:
        log_phi(
            db, user_id=user.id, patient_id=patient_id, action="view",
            resource="patient_document_list", tenant_id=p.tenant_id,
        )
    except Exception:
        pass
    return [
        DocumentOut(
            id=d.id, patient_id=d.patient_id, title=d.title,
            description=d.description, file_name=d.file_name,
            file_size=d.file_size, mime_type=d.mime_type,
            document_date=d.document_date.isoformat() if d.document_date else None,
            created_at=d.created_at.isoformat(),
        )
        for d in docs
    ]


@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    # Patient documents contain PHI; platform superadmins must never access them.
    block_superadmin_phi(user)

    doc = db.get(PatientDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    patient = db.query(Patient).filter(Patient.id == doc.patient_id).first()
    if not patient or patient.tenant_id != doc.tenant_id:
        # Reject inconsistent ownership records rather than deleting ambiguous PHI.
        raise HTTPException(404, "Document not found")

    if user.role == "patient":
        if patient.user_id != user.id or patient.tenant_id != user.tenant_id:
            raise HTTPException(403, "Cannot delete this document")
    else:
        require_permission("medical_records", "delete", "admin", "doctor", "receptionist")(user, db)
        allowed_tenants = tenant_scope_ids(user, db)
        if not allowed_tenants or doc.tenant_id not in allowed_tenants:
            raise HTTPException(403, "Access denied")

    if os.path.exists(doc.file_path):
        os.remove(doc.file_path)
    db.delete(doc)
    db.commit()
    log_activity(db, user_id=user.id, action="patient_doc.delete",
                 entity="patient_document", entity_id=doc_id, request=request)
