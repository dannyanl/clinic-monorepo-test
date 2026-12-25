from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import ClinicalEncounter, ClinicalOrder, Doctor, Tenant, User
from app.models.imaging import ImagingAttachment, ImagingEvent, ImagingModality, ImagingReport, ImagingStudy
from app.schemas.imaging import (
    ImagingModalityCreate, ImagingStudyCreate, ImagingSchedule, ImagingPerformed,
    ImagingReportCreate, ImagingReportAmendment,
)
from app.services.medical_file_validation import validate_medical_upload
from app.services.storage_service import delete_stored_file, read_stored_file, save_upload

router = APIRouter()
READ = ("admin", "doctor", "receptionist", "nurse")
WRITE = ("admin", "doctor", "nurse")
REPORT = ("admin", "doctor")
ALLOWED_MIMES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}


def _now():
    return datetime.now(timezone.utc)


def _utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(422, "Date/time must include a timezone")
    return value.astimezone(timezone.utc)


def _study(study_id, user, db, lock=False):
    q = db.query(ImagingStudy).filter(
        ImagingStudy.id == study_id,
        ImagingStudy.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.join(ClinicalEncounter, ClinicalEncounter.id == ImagingStudy.encounter_id).filter(
            ClinicalEncounter.doctor_id == doctor.id
        )
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row:
        raise HTTPException(404, "Imaging study not found")
    assert_own_tenant(user, row.tenant_id, db)
    return row


def _audit(db, user, row, request, action, resource="imaging_study"):
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action=action,
            resource=resource, resource_id=row.id, tenant_id=row.tenant_id, request=request)


def _event(db, row, user, kind, description, at=None):
    db.add(ImagingEvent(tenant_id=row.tenant_id, study_id=row.id, event_type=kind,
                        description=description, created_by_id=user.id, occurred_at=at or _now()))


def _serialize(row, db):
    modality = db.query(ImagingModality).filter(
        ImagingModality.id == row.modality_id, ImagingModality.tenant_id == row.tenant_id
    ).first()
    reports = db.query(ImagingReport).filter(
        ImagingReport.study_id == row.id, ImagingReport.tenant_id == row.tenant_id
    ).order_by(ImagingReport.created_at.asc(), ImagingReport.id.asc()).all()
    events = db.query(ImagingEvent).filter(
        ImagingEvent.study_id == row.id, ImagingEvent.tenant_id == row.tenant_id
    ).order_by(ImagingEvent.occurred_at.asc(), ImagingEvent.id.asc()).all()
    attachments = db.query(ImagingAttachment).filter(
        ImagingAttachment.study_id == row.id, ImagingAttachment.tenant_id == row.tenant_id
    ).order_by(ImagingAttachment.created_at.asc()).all()
    return {
        "id": row.id, "encounter_id": row.encounter_id, "clinical_order_id": row.clinical_order_id,
        "patient_id": row.patient_id, "modality_id": row.modality_id,
        "modality": {"code": modality.code, "name": modality.name} if modality else None,
        "study_name": row.study_name, "body_site": row.body_site, "laterality": row.laterality,
        "priority": row.priority, "status": row.status, "instructions": row.instructions,
        "scheduled_at": row.scheduled_at, "room": row.room,
        "estimated_duration_minutes": row.estimated_duration_minutes, "performed_at": row.performed_at,
        "performed_by_id": row.performed_by_id,
        "reports": [{
            "id": x.id, "findings": x.findings, "impression": x.impression,
            "recommendations": x.recommendations, "status": x.status,
            "amendment_reason": x.amendment_reason, "amended_from_id": x.amended_from_id,
            "created_by_id": x.created_by_id, "signed_by_id": x.signed_by_id,
            "signed_at": x.signed_at, "created_at": x.created_at,
        } for x in reports],
        "events": [{"id": x.id, "event_type": x.event_type, "description": x.description,
                    "created_by_id": x.created_by_id, "occurred_at": x.occurred_at} for x in events],
        "attachments": [{"id": x.id, "filename": x.filename, "content_type": x.content_type,
                         "size_bytes": x.size_bytes, "uploaded_by_id": x.uploaded_by_id,
                         "created_at": x.created_at} for x in attachments],
        "created_at": row.created_at, "updated_at": row.updated_at,
    }


@router.get("/modalities", dependencies=[Depends(require_permission("imaging", "read", *READ))])
def list_modalities(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    rows = db.query(ImagingModality).filter(
        ImagingModality.tenant_id.in_(tenant_scope_ids(user, db)), ImagingModality.is_active.is_(True)
    ).order_by(ImagingModality.name.asc()).all()
    for x in rows:
        log_phi(db, user_id=user.id, patient_id=None, action="view", resource="imaging_modality",
                resource_id=x.id, tenant_id=x.tenant_id, request=request)
    return [{"id": x.id, "code": x.code, "name": x.name, "description": x.description} for x in rows]


@router.post("/modalities", status_code=201, dependencies=[Depends(require_permission("imaging", "write", "admin"))])
def create_modality(payload: ImagingModalityCreate, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    code = payload.code.strip().upper()
    if db.query(ImagingModality.id).filter(
        ImagingModality.tenant_id == user.tenant_id, ImagingModality.code == code
    ).first():
        raise HTTPException(409, "Imaging modality code already exists")
    row = ImagingModality(tenant_id=user.tenant_id, code=code, name=payload.name.strip(),
                          description=payload.description, is_active=True)
    db.add(row)
    db.flush()
    log_phi(db, user_id=user.id, patient_id=None, action="create", resource="imaging_modality",
            resource_id=row.id, tenant_id=row.tenant_id, request=request)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name, "description": row.description}


@router.get("", dependencies=[Depends(require_permission("imaging", "read", *READ))])
def list_studies(status: str | None = Query(default=None, max_length=24), patient_id: int | None = Query(default=None, ge=1),
                 limit: int = Query(default=50, ge=1, le=100), request: Request = None,
                 db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    q = db.query(ImagingStudy).filter(ImagingStudy.tenant_id.in_(tenant_scope_ids(user, db)))
    if status:
        q = q.filter(ImagingStudy.status == status)
    if patient_id:
        q = q.filter(ImagingStudy.patient_id == patient_id)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.join(ClinicalEncounter, ClinicalEncounter.id == ImagingStudy.encounter_id).filter(
            ClinicalEncounter.doctor_id == doctor.id
        )
    rows = q.order_by(ImagingStudy.created_at.desc()).limit(limit).all()
    for row in rows:
        _audit(db, user, row, request, "view")
    result = [_serialize(x, db) for x in rows]
    if user.role == "receptionist":
        # Scheduling staff can see the queue, but not radiology findings or image files.
        for item in result:
            item["reports"] = [
                {"id": report["id"], "status": report["status"], "signed_at": report["signed_at"]}
                for report in item["reports"]
            ]
            item["attachments"] = []
    return result


@router.post("", status_code=201, dependencies=[Depends(require_permission("imaging", "write", *WRITE))])
def create_study(payload: ImagingStudyCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == payload.encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
        ClinicalEncounter.status.in_(("draft", "in_progress")),
    ).with_for_update().first()
    if not encounter:
        raise HTTPException(404, "Open clinical encounter not found")
    modality = db.query(ImagingModality).filter(
        ImagingModality.id == payload.modality_id, ImagingModality.tenant_id == encounter.tenant_id,
        ImagingModality.is_active.is_(True),
    ).first()
    if not modality:
        raise HTTPException(404, "Active imaging modality not found in this clinic")
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == encounter.tenant_id).first()
        if not doctor or encounter.doctor_id != doctor.id:
            raise HTTPException(403, "Doctors may only request imaging for their own encounters")
    clinical_order = ClinicalOrder(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, patient_id=encounter.patient_id,
        order_type="imaging", status="requested", priority=payload.priority,
        code=modality.code, description=payload.study_name.strip(), instructions=payload.instructions,
        requested_by_id=user.id,
    )
    db.add(clinical_order)
    db.flush()
    row = ImagingStudy(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, clinical_order_id=clinical_order.id,
        patient_id=encounter.patient_id, modality_id=modality.id, study_name=payload.study_name.strip(),
        body_site=payload.body_site.strip(), laterality=payload.laterality, priority=payload.priority,
        status="requested", instructions=payload.instructions,
        estimated_duration_minutes=payload.estimated_duration_minutes, requested_by_id=user.id,
    )
    db.add(row)
    db.flush()
    _event(db, row, user, "study_requested", "Imaging study requested")
    _audit(db, user, row, request, "create")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/{study_id}/schedule", dependencies=[Depends(require_permission("imaging", "write", "admin", "receptionist", "nurse"))])
def schedule_study(study_id: int, payload: ImagingSchedule, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _study(study_id, user, db, lock=True)
    if row.status != "requested":
        raise HTTPException(409, "Only requested studies can be scheduled")
    # Serialize room booking decisions per clinic to prevent concurrent phantom bookings.
    db.query(Tenant).filter(Tenant.id == row.tenant_id).with_for_update().first()
    start = _utc(payload.scheduled_at)
    end = start + timedelta(minutes=row.estimated_duration_minutes)
    candidates = db.query(ImagingStudy).filter(
        ImagingStudy.tenant_id == row.tenant_id, ImagingStudy.room == payload.room.strip(),
        ImagingStudy.status.in_(("scheduled", "in_progress")),
    ).with_for_update().all()
    for other in candidates:
        if not other.scheduled_at:
            continue
        other_start = other.scheduled_at.replace(tzinfo=timezone.utc) if other.scheduled_at.tzinfo is None else other.scheduled_at.astimezone(timezone.utc)
        other_end = other_start + timedelta(minutes=other.estimated_duration_minutes)
        if other_start < end and other_end > start:
            raise HTTPException(409, "Imaging room already has an overlapping booking")
    row.scheduled_at = start
    row.room = payload.room.strip()
    row.status = "scheduled"
    _event(db, row, user, "study_scheduled", f"Scheduled in {row.room}", start)
    _audit(db, user, row, request, "edit")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/{study_id}/perform", dependencies=[Depends(require_permission("imaging", "write", *WRITE))])
def perform_study(study_id: int, payload: ImagingPerformed, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _study(study_id, user, db, lock=True)
    if row.status not in {"requested", "scheduled", "in_progress"}:
        raise HTTPException(409, "Study cannot be marked performed from its current state")
    performed = _utc(payload.performed_at or _now())
    if row.scheduled_at and performed < (row.scheduled_at.replace(tzinfo=timezone.utc) if row.scheduled_at.tzinfo is None else row.scheduled_at.astimezone(timezone.utc)):
        raise HTTPException(422, "Performed time cannot predate scheduled time")
    row.performed_at = performed
    row.performed_by_id = user.id
    row.status = "performed"
    if row.clinical_order_id:
        linked = db.get(ClinicalOrder, row.clinical_order_id)
        if linked and linked.tenant_id == row.tenant_id:
            linked.status = "in_progress"
    _event(db, row, user, "study_performed", payload.notes or "Study performed", performed)
    _audit(db, user, row, request, "edit")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/{study_id}/reports", status_code=201, dependencies=[Depends(require_permission("imaging", "write", *REPORT))])
def create_report(study_id: int, payload: ImagingReportCreate, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _study(study_id, user, db, lock=True)
    if row.status not in {"performed", "reported"}:
        raise HTTPException(409, "Study must be performed before reporting")
    pending = db.query(ImagingReport.id).filter(
        ImagingReport.study_id == row.id, ImagingReport.tenant_id == row.tenant_id,
        ImagingReport.status == "draft",
    ).first()
    if pending:
        raise HTTPException(409, "A report draft is already awaiting finalization")
    report = ImagingReport(tenant_id=row.tenant_id, study_id=row.id, findings=payload.findings,
                           impression=payload.impression, recommendations=payload.recommendations,
                           status="draft", created_by_id=user.id)
    db.add(report)
    _event(db, row, user, "report_drafted", "Radiology report drafted")
    _audit(db, user, row, request, "create", "imaging_report")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/{study_id}/reports/{report_id}/finalize", dependencies=[Depends(require_permission("imaging", "write", *REPORT))])
def finalize_report(study_id: int, report_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _study(study_id, user, db, lock=True)
    report = db.query(ImagingReport).filter(
        ImagingReport.id == report_id, ImagingReport.study_id == row.id,
        ImagingReport.tenant_id == row.tenant_id,
    ).with_for_update().first()
    if not report:
        raise HTTPException(404, "Imaging report not found")
    if report.status != "draft":
        raise HTTPException(409, "Only draft reports can be finalized")
    report.status = "final"
    report.signed_by_id = user.id
    report.signed_at = _now()
    row.status = "reported"
    if row.clinical_order_id:
        linked = db.get(ClinicalOrder, row.clinical_order_id)
        if linked and linked.tenant_id == row.tenant_id:
            linked.status = "completed"
            linked.result_summary = report.impression
    _event(db, row, user, "report_finalized", "Radiology report finalized", report.signed_at)
    _audit(db, user, row, request, "verify", "imaging_report")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/{study_id}/reports/{report_id}/amendments", status_code=201, dependencies=[Depends(require_permission("imaging", "write", *REPORT))])
def amend_report(study_id: int, report_id: int, payload: ImagingReportAmendment, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _study(study_id, user, db, lock=True)
    previous = db.query(ImagingReport).filter(
        ImagingReport.id == report_id, ImagingReport.study_id == row.id,
        ImagingReport.tenant_id == row.tenant_id, ImagingReport.status == "final",
    ).first()
    if not previous:
        raise HTTPException(404, "Final imaging report not found")
    latest_final = db.query(ImagingReport).filter(
        ImagingReport.study_id == row.id, ImagingReport.tenant_id == row.tenant_id,
        ImagingReport.status == "final",
    ).order_by(ImagingReport.created_at.desc(), ImagingReport.id.desc()).first()
    if not latest_final or latest_final.id != previous.id:
        raise HTTPException(409, "Only the latest finalized report can be amended")
    pending = db.query(ImagingReport.id).filter(
        ImagingReport.study_id == row.id, ImagingReport.tenant_id == row.tenant_id,
        ImagingReport.status == "draft",
    ).first()
    if pending:
        raise HTTPException(409, "A report amendment is already awaiting finalization")
    amended = ImagingReport(
        tenant_id=row.tenant_id, study_id=row.id, findings=payload.findings, impression=payload.impression,
        recommendations=payload.recommendations, status="draft", amendment_reason=payload.amendment_reason,
        amended_from_id=previous.id, created_by_id=user.id,
    )
    db.add(amended)
    _event(db, row, user, "report_amended", "Radiology report amendment drafted")
    _audit(db, user, row, request, "edit", "imaging_report")
    db.commit()
    db.refresh(row)
    return _serialize(row, db)


@router.post("/{study_id}/attachments", status_code=201, dependencies=[Depends(require_permission("imaging", "write", *WRITE))])
async def upload_attachment(study_id: int, request: Request, file: UploadFile = File(...),
                            db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _study(study_id, user, db)
    mime = file.content_type or ""
    if mime not in ALLOWED_MIMES:
        raise HTTPException(415, "Imaging attachment type is not allowed; upload PDF, JPEG, PNG or WebP")
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if not content:
        raise HTTPException(400, "Uploaded file is empty")
    if len(content) > max_bytes:
        raise HTTPException(413, f"Max upload size is {settings.MAX_UPLOAD_MB}MB")
    if not validate_medical_upload(file.filename, mime, content):
        raise HTTPException(415, "File extension, media type, or file structure is invalid")
    from io import BytesIO
    file.file = BytesIO(content)
    try:
        storage_path, size = save_upload(file, subdir=f"tenant_{row.tenant_id}/imaging_study_{row.id}")
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(503, "Private imaging storage is unavailable") from exc
    finally:
        await file.close()
    att = ImagingAttachment(
        tenant_id=row.tenant_id, study_id=row.id,
        filename=Path(file.filename or "imaging-file").name[:255],
        content_type=mime, size_bytes=size, storage_path=storage_path, uploaded_by_id=user.id,
    )
    try:
        db.add(att)
        db.flush()
        log_phi(db, user_id=user.id, patient_id=row.patient_id, action="edit",
                resource="imaging_attachment", resource_id=att.id, tenant_id=row.tenant_id, request=request)
        db.commit()
        db.refresh(att)
    except Exception:
        db.rollback()
        try:
            delete_stored_file(storage_path)
        except Exception:
            pass
        raise
    return {"id": att.id, "filename": att.filename, "content_type": att.content_type, "size_bytes": att.size_bytes}


@router.get("/attachments/{attachment_id}/download", dependencies=[Depends(require_permission("imaging", "read", *READ))])
def download_attachment(attachment_id: int, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    att = db.query(ImagingAttachment).filter(
        ImagingAttachment.id == attachment_id,
        ImagingAttachment.tenant_id.in_(tenant_scope_ids(user, db)),
    ).first()
    if not att:
        raise HTTPException(404, "Imaging attachment not found")
    if user.role == "receptionist":
        raise HTTPException(403, "Receptionists cannot download clinical imaging files")
    study = _study(att.study_id, user, db)
    try:
        content = read_stored_file(att.storage_path)
    except (FileNotFoundError, PermissionError, ValueError):
        raise HTTPException(404, "Imaging attachment file not found")
    except (OSError, RuntimeError):
        raise HTTPException(503, "Private imaging storage is unavailable")
    log_phi(db, user_id=user.id, patient_id=study.patient_id, action="download",
            resource="imaging_attachment", resource_id=att.id, tenant_id=study.tenant_id, request=request)
    return Response(content=content, media_type=att.content_type, headers={
        "Content-Disposition": f'attachment; filename="{att.filename.replace(chr(34), "")}"',
        "Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff",
    })
