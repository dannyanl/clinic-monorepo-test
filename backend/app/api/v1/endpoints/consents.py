from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import block_superadmin_phi
from app.database.database import get_db
from app.models import Appointment, ConsentSignature, ConsentTemplate, Patient, User
from app.models.consent import consent_digest

router = APIRouter()


class TemplateIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    version: int = Field(default=1, ge=1)

    @field_validator("code", "title", "body")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Field cannot be blank")
        return value


class SignIn(BaseModel):
    template_id: int = Field(ge=1)
    signature_text: str = Field(min_length=1, max_length=255)
    appointment_id: int | None = Field(default=None, ge=1)

    @field_validator("signature_text")
    @classmethod
    def reject_blank_signature(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Signature cannot be blank")
        return value


@router.get("/templates")
def list_templates(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    # Shared legacy templates remain readable; clinic templates are visible
    # only inside their owning tenant.
    query = db.query(ConsentTemplate).filter(ConsentTemplate.active == "active")
    if user.role == "superadmin":
        query = query.filter(ConsentTemplate.tenant_id.is_(None))
    else:
        query = query.filter(or_(ConsentTemplate.tenant_id.is_(None), ConsentTemplate.tenant_id == user.tenant_id))
    return [
        {"id": t.id, "code": t.code, "title": t.title, "version": t.version}
        for t in query.order_by(ConsentTemplate.id).all()
    ]


@router.get("/templates/{tid}")
def get_template(
    tid: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    query = db.query(ConsentTemplate).filter(
        ConsentTemplate.id == tid, ConsentTemplate.active == "active"
    )
    if user.role == "superadmin":
        query = query.filter(ConsentTemplate.tenant_id.is_(None))
    else:
        query = query.filter(or_(ConsentTemplate.tenant_id.is_(None), ConsentTemplate.tenant_id == user.tenant_id))
    t = query.first()
    if not t:
        raise HTTPException(404, "Not found")
    return {"id": t.id, "code": t.code, "title": t.title, "body": t.body, "version": t.version}


@router.post("/templates", status_code=201,
             dependencies=[Depends(require_permission("admin", "write", "admin"))])
def create_template(
    payload: TemplateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    if user.role != "superadmin" and user.tenant_id is None:
        raise HTTPException(403, "A clinic administrator must belong to a clinic")
    if db.query(ConsentTemplate).filter(ConsentTemplate.code == payload.code).first():
        raise HTTPException(409, "Template exists; create a new version instead")
    t = ConsentTemplate(**payload.model_dump(), tenant_id=user.tenant_id)
    try:
        db.add(t)
        db.commit()
        db.refresh(t)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Template code already exists") from exc
    return {"id": t.id, "version": t.version}


@router.put("/templates/{tid}",
            dependencies=[Depends(require_permission("admin", "write", "admin"))])
def update_template_version(
    tid: int,
    payload: TemplateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    template = db.get(ConsentTemplate, tid)
    if not template or template.active != "active":
        raise HTTPException(404, "Active consent template not found")
    if user.role == "superadmin":
        if template.tenant_id is not None:
            raise HTTPException(403, "Platform administrators may only update global templates")
    elif template.tenant_id != user.tenant_id:
        raise HTTPException(404, "Active consent template not found")
    if payload.code != template.code:
        raise HTTPException(422, "Template code is immutable")
    if payload.version != template.version + 1:
        raise HTTPException(409, "Template version must increase by exactly one")
    current_version = template.version
    result = db.execute(
        update(ConsentTemplate)
        .where(
            ConsentTemplate.id == tid,
            ConsentTemplate.active == "active",
            ConsentTemplate.version == current_version,
        )
        .values(
            title=payload.title,
            body=payload.body,
            version=payload.version,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Template was updated concurrently; reload and retry")
    db.commit()
    return {"id": tid, "version": payload.version}


@router.post("/sign", status_code=201,
             dependencies=[Depends(require_permission("patients", "write", "patient"))])
def sign(payload: SignIn, request: Request,
         user: User = Depends(get_current_active_user),
         db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    p = db.query(Patient).filter(
        Patient.user_id == user.id,
        Patient.tenant_id == user.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not p:
        raise HTTPException(403, "Patient required")

    appointment = None
    if payload.appointment_id is not None:
        appointment = db.query(Appointment).filter(
            Appointment.id == payload.appointment_id,
            Appointment.patient_id == p.id,
            Appointment.tenant_id == p.tenant_id,
            Appointment.deleted_at.is_(None),
        ).first()
        if not appointment:
            raise HTTPException(404, "Appointment not found for this patient")

    # Lock the template row first so signing cannot race a concurrent version update.
    # Under READ COMMITTED, a waiter reads the committed version after the updater.
    t = (
        db.query(ConsentTemplate)
        .filter(
            ConsentTemplate.id == payload.template_id,
            or_(ConsentTemplate.tenant_id.is_(None), ConsentTemplate.tenant_id == p.tenant_id),
        )
        .with_for_update()
        .first()
    )
    if not t or t.active != "active":
        raise HTTPException(404, "Active consent template not found")

    # Serialize same-patient/same-template/same-version signing on PostgreSQL.
    if db.bind and db.bind.dialect.name == "postgresql":
        lock_key = f"clinix:consent:{p.id}:{t.id}:{t.version}"
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"), {"lock_key": lock_key})

    existing = db.query(ConsentSignature).filter(
        ConsentSignature.patient_id == p.id,
        ConsentSignature.template_id == t.id,
        ConsentSignature.template_version == t.version,
    ).first()
    if existing:
        raise HTTPException(409, "This consent version has already been signed")

    snapshot_payload = {
        "template_id": t.id,
        "code": t.code,
        "title": t.title,
        "version": t.version,
        "body": t.body,
    }
    snapshot_hash = consent_digest(snapshot_payload)
    signed_at = datetime.utcnow()
    signature_payload = {
        "patient_id": p.id,
        "template_id": t.id,
        "template_version": t.version,
        "signature_text": payload.signature_text,
        "snapshot_sha256": snapshot_hash,
        "signed_at": signed_at.isoformat(),
    }
    # Preserve the legacy digest format for unlinked signatures. For new
    # appointment-linked signatures, bind the association into the evidence hash.
    if appointment is not None:
        signature_payload["appointment_id"] = appointment.id
    signature_hash = consent_digest(signature_payload)
    sig = ConsentSignature(
        template_id=t.id, template_version=t.version, patient_id=p.id,
        appointment_id=appointment.id if appointment else None,
        signature_text=payload.signature_text, snapshot=t.body,
        snapshot_code=t.code, snapshot_title=t.title,
        snapshot_sha256=snapshot_hash, signature_sha256=signature_hash,
        signed_at=signed_at,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    try:
        db.add(sig)
        # Complete all fallible reads before log_phi commits the signature
        # and its audit event in one transaction.
        db.flush()
        db.refresh(sig)
        log_phi(
            db, user_id=user.id, patient_id=p.id, action="edit",
            resource="consent_signature", resource_id=sig.id,
            tenant_id=p.tenant_id, request=request,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This consent version has already been signed") from exc
    return {"id": sig.id, "template_id": t.id, "template_version": t.version,
            "signed_at": sig.signed_at, "appointment_id": sig.appointment_id}


@router.get("/me",
           dependencies=[Depends(require_permission("patients", "read", "patient"))])
def my_consents(request: Request, user: User = Depends(get_current_active_user),
                db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    p = db.query(Patient).filter(
        Patient.user_id == user.id,
        Patient.tenant_id == user.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not p:
        return []
    sigs = db.query(ConsentSignature).filter(
        ConsentSignature.patient_id == p.id
    ).order_by(ConsentSignature.signed_at.desc(), ConsentSignature.id.desc()).all()
    log_phi(
        db, user_id=user.id, patient_id=p.id, action="view",
        resource="consent_signatures", tenant_id=p.tenant_id, request=request,
    )
    return [
        {"id": s.id, "template_id": s.template_id,
         "template_version": s.template_version, "appointment_id": s.appointment_id, "signed_at": s.signed_at}
        for s in sigs
    ]
