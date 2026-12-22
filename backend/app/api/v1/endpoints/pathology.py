from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import ClinicalEncounter, ClinicalOrder, Doctor, User
from app.models.laboratory import LabOrder, LabSpecimen
from app.models.pathology import PathologyCase, PathologyEvent, PathologyReport, PathologySpecimen
from app.schemas.pathology import PathologyCaseCreate, PathologyTransition, PathologyReportCreate, PathologyReportAmendment

router = APIRouter()
READ = ("admin", "doctor", "nurse")
WRITE = ("admin", "doctor", "nurse")
REPORT = ("admin", "doctor")


def _now():
    return datetime.now(timezone.utc)


def _case(case_id, user, db, lock=False):
    q = db.query(PathologyCase).filter(
        PathologyCase.id == case_id,
        PathologyCase.tenant_id.in_(tenant_scope_ids(user, db)),
    )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.join(ClinicalEncounter, ClinicalEncounter.id == PathologyCase.encounter_id).filter(
            ClinicalEncounter.doctor_id == doctor.id
        )
    if lock:
        q = q.with_for_update()
    row = q.first()
    if not row:
        raise HTTPException(404, "Pathology case not found")
    assert_own_tenant(user, row.tenant_id, db)
    return row


def _event(db, row, user, kind, description):
    db.add(PathologyEvent(tenant_id=row.tenant_id, case_id=row.id, event_type=kind,
                          description=description, created_by_id=user.id, occurred_at=_now()))


def _audit(db, user, row, request, action, resource="pathology_case"):
    log_phi(db, user_id=user.id, patient_id=row.patient_id, action=action,
            resource=resource, resource_id=row.id, tenant_id=row.tenant_id, request=request)


def _serialize(row, db, include_report=True):
    specimens = db.query(PathologySpecimen).filter(
        PathologySpecimen.case_id == row.id, PathologySpecimen.tenant_id == row.tenant_id
    ).order_by(PathologySpecimen.id.asc()).all()
    reports = db.query(PathologyReport).filter(
        PathologyReport.case_id == row.id, PathologyReport.tenant_id == row.tenant_id
    ).order_by(PathologyReport.created_at.asc(), PathologyReport.id.asc()).all()
    events = db.query(PathologyEvent).filter(
        PathologyEvent.case_id == row.id, PathologyEvent.tenant_id == row.tenant_id
    ).order_by(PathologyEvent.occurred_at.asc(), PathologyEvent.id.asc()).all()
    return {
        "id": row.id, "encounter_id": row.encounter_id, "clinical_order_id": row.clinical_order_id,
        "lab_specimen_id": row.lab_specimen_id, "patient_id": row.patient_id,
        "accession_number": row.accession_number, "case_type": row.case_type,
        "status": row.status, "priority": row.priority, "clinical_history": row.clinical_history,
        "received_at": row.received_at,
        "specimens": [{"id": x.id, "barcode": x.barcode, "site": x.site,
                       "container_label": x.container_label, "fixative": x.fixative,
                       "condition": x.condition, "notes": x.notes} for x in specimens],
        "reports": ([{"id": x.id, "macroscopic_description": x.macroscopic_description,
                      "microscopic_description": x.microscopic_description, "diagnosis": x.diagnosis,
                      "comment": x.comment, "status": x.status, "amendment_reason": x.amendment_reason,
                      "amended_from_id": x.amended_from_id, "created_by_id": x.created_by_id,
                      "signed_by_id": x.signed_by_id, "signed_at": x.signed_at} for x in reports]
                    if include_report else [{"id": x.id, "status": x.status, "signed_at": x.signed_at} for x in reports]),
        "events": [{"id": x.id, "event_type": x.event_type, "description": x.description,
                    "created_by_id": x.created_by_id, "occurred_at": x.occurred_at} for x in events],
    }


@router.get("", dependencies=[Depends(require_permission("pathology", "read", *READ))])
def list_cases(status: str | None = Query(default=None, max_length=24), limit: int = Query(default=100, ge=1, le=200),
               request: Request = None, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    allowed = {"received", "grossing", "processing", "slides_ready", "diagnosis_pending", "reported", "cancelled"}
    if status and status not in allowed:
        raise HTTPException(422, "Unsupported pathology status")
    q = db.query(PathologyCase).filter(PathologyCase.tenant_id.in_(tenant_scope_ids(user, db)))
    if status:
        q = q.filter(PathologyCase.status == status)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        q = q.join(ClinicalEncounter, ClinicalEncounter.id == PathologyCase.encounter_id).filter(ClinicalEncounter.doctor_id == doctor.id)
    rows = q.order_by(PathologyCase.received_at.desc()).limit(limit).all()
    for row in rows:
        _audit(db, user, row, request, "view")
    db.commit()
    return [_serialize(row, db, include_report=user.role in REPORT) for row in rows]


@router.post("", status_code=201, dependencies=[Depends(require_permission("pathology", "write", *WRITE))])
def create_case(payload: PathologyCaseCreate, request: Request, db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    encounter = db.query(ClinicalEncounter).filter(
        ClinicalEncounter.id == payload.encounter_id,
        ClinicalEncounter.tenant_id.in_(tenant_scope_ids(user, db)),
    ).with_for_update().first()
    if not encounter or encounter.status == "completed":
        raise HTTPException(404, "Open clinical encounter not found")
    assert_own_tenant(user, encounter.tenant_id, db)
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(Doctor.user_id == user.id, Doctor.tenant_id == encounter.tenant_id).first()
        if not doctor or encounter.doctor_id != doctor.id:
            raise HTTPException(403, "Doctors may only request pathology for their own encounters")
    if db.query(PathologyCase.id).filter(
        PathologyCase.tenant_id == encounter.tenant_id,
        PathologyCase.accession_number == payload.accession_number,
    ).first():
        raise HTTPException(409, "Accession number already exists")
    # Reject known barcode collisions before creating the clinical order or
    # writing PHI audit rows. The unique tenant/barcode index remains the
    # final concurrency guard at the database level.
    requested_barcodes = [item.barcode.strip() for item in payload.specimens]
    if len(requested_barcodes) != len(set(requested_barcodes)):
        raise HTTPException(409, "Duplicate specimen barcode in pathology case")
    if db.query(PathologySpecimen.id).filter(
        PathologySpecimen.tenant_id == encounter.tenant_id,
        PathologySpecimen.barcode.in_(requested_barcodes),
    ).first():
        raise HTTPException(409, "Specimen barcode already exists")
    if payload.lab_specimen_id:
        linked = db.query(LabSpecimen).join(
            LabOrder, LabOrder.id == LabSpecimen.order_id
        ).filter(
            LabSpecimen.id == payload.lab_specimen_id,
            LabSpecimen.tenant_id == encounter.tenant_id,
            LabOrder.tenant_id == encounter.tenant_id,
            LabOrder.encounter_id == encounter.id,
            LabOrder.patient_id == encounter.patient_id,
        ).first()
        if not linked:
            raise HTTPException(404, "Linked laboratory specimen not found for this patient and encounter")
    clinical_order = ClinicalOrder(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, patient_id=encounter.patient_id,
        order_type="pathology", status="requested", priority=payload.priority,
        code=payload.case_type.upper(), description=f"Anatomical pathology: {payload.accession_number}",
        instructions=payload.clinical_history, requested_by_id=user.id,
    )
    db.add(clinical_order)
    db.flush()
    row = PathologyCase(
        tenant_id=encounter.tenant_id, encounter_id=encounter.id, clinical_order_id=clinical_order.id,
        lab_specimen_id=payload.lab_specimen_id, patient_id=encounter.patient_id,
        accession_number=payload.accession_number, case_type=payload.case_type,
        priority=payload.priority, clinical_history=payload.clinical_history, requested_by_id=user.id,
    )
    db.add(row)
    db.flush()
    for item in payload.specimens:
        db.add(PathologySpecimen(tenant_id=row.tenant_id, case_id=row.id, barcode=item.barcode.strip(),
                                 site=item.site.strip(), container_label=item.container_label,
                                 fixative=item.fixative, notes=item.notes))
    _event(db, row, user, "received", "Pathology case and specimen containers registered")
    _audit(db, user, row, request, "create")
    db.commit()
    db.refresh(row)
    return _serialize(row, db, include_report=True)


@router.post("/{case_id}/transition", dependencies=[Depends(require_permission("pathology", "write", *WRITE))])
def transition_case(case_id: int, payload: PathologyTransition, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _case(case_id, user, db, lock=True)
    if row.status in {"reported", "cancelled"}:
        raise HTTPException(409, "Terminal pathology case cannot be advanced")
    sequence = ["received", "grossing", "processing", "slides_ready", "diagnosis_pending"]
    if sequence.index(payload.status) != sequence.index(row.status) + 1:
        raise HTTPException(409, "Pathology stages must advance one step at a time")
    row.status = payload.status
    row.updated_at = _now()
    if row.clinical_order_id:
        order = db.query(ClinicalOrder).filter(
            ClinicalOrder.id == row.clinical_order_id,
            ClinicalOrder.tenant_id == row.tenant_id,
        ).first()
        if order:
            order.status = "in_progress"
    _event(db, row, user, payload.status, (payload.description or f"Case advanced to {payload.status}").strip())
    _audit(db, user, row, request, "update")
    db.commit()
    db.refresh(row)
    return _serialize(row, db, include_report=user.role in REPORT)


@router.post("/{case_id}/reports", status_code=201, dependencies=[Depends(require_permission("pathology", "write", *REPORT))])
def create_report(case_id: int, payload: PathologyReportCreate, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _case(case_id, user, db, lock=True)
    if row.status != "diagnosis_pending":
        raise HTTPException(409, "Case must reach diagnosis pending before reporting")
    if db.query(PathologyReport.id).filter(
        PathologyReport.case_id == row.id, PathologyReport.tenant_id == row.tenant_id,
        PathologyReport.status == "draft",
    ).first():
        raise HTTPException(409, "A draft report already exists")
    report = PathologyReport(
        tenant_id=row.tenant_id, case_id=row.id,
        macroscopic_description=payload.macroscopic_description,
        microscopic_description=payload.microscopic_description, diagnosis=payload.diagnosis,
        comment=payload.comment, created_by_id=user.id,
    )
    db.add(report)
    _event(db, row, user, "report_drafted", "Anatomical pathology report saved as draft")
    _audit(db, user, row, request, "create", "pathology_report")
    db.commit()
    db.refresh(row)
    return _serialize(row, db, include_report=True)


@router.post("/{case_id}/reports/{report_id}/finalize", dependencies=[Depends(require_permission("pathology", "write", *REPORT))])
def finalize_report(case_id: int, report_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _case(case_id, user, db, lock=True)
    report = db.query(PathologyReport).filter(
        PathologyReport.id == report_id, PathologyReport.case_id == row.id,
        PathologyReport.tenant_id == row.tenant_id,
    ).with_for_update().first()
    if not report:
        raise HTTPException(404, "Pathology report not found")
    if report.status != "draft":
        raise HTTPException(409, "Only draft reports can be finalized")
    report.status = "final"
    report.signed_by_id = user.id
    report.signed_at = _now()
    row.status = "reported"
    if row.clinical_order_id:
        order = db.query(ClinicalOrder).filter(
            ClinicalOrder.id == row.clinical_order_id,
            ClinicalOrder.tenant_id == row.tenant_id,
        ).first()
        if order:
            order.status = "completed"
            order.result_summary = report.diagnosis
    _event(db, row, user, "report_signed", "Anatomical pathology report signed and finalized")
    _audit(db, user, row, request, "sign", "pathology_report")
    db.commit()
    db.refresh(row)
    return _serialize(row, db, include_report=True)


@router.post("/{case_id}/reports/{report_id}/amendments", status_code=201, dependencies=[Depends(require_permission("pathology", "write", *REPORT))])
def amend_report(case_id: int, report_id: int, payload: PathologyReportAmendment, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    block_superadmin_phi(user)
    row = _case(case_id, user, db, lock=True)
    report = db.query(PathologyReport).filter(
        PathologyReport.id == report_id, PathologyReport.case_id == row.id,
        PathologyReport.tenant_id == row.tenant_id,
    ).with_for_update().first()
    if not report:
        raise HTTPException(404, "Pathology report not found")
    if report.status != "final":
        raise HTTPException(409, "Only a signed report can be amended")
    latest = db.query(PathologyReport).filter(
        PathologyReport.case_id == row.id, PathologyReport.tenant_id == row.tenant_id,
        PathologyReport.status == "final",
    ).order_by(PathologyReport.created_at.desc(), PathologyReport.id.desc()).first()
    if latest and latest.id != report.id:
        raise HTTPException(409, "Only the latest signed report can be amended")
    amendment = PathologyReport(
        tenant_id=row.tenant_id, case_id=row.id,
        macroscopic_description=payload.macroscopic_description,
        microscopic_description=payload.microscopic_description, diagnosis=payload.diagnosis,
        comment=payload.comment, amendment_reason=payload.amendment_reason.strip(),
        amended_from_id=report.id, created_by_id=user.id,
    )
    db.add(amendment)
    _event(db, row, user, "report_amended", "A traceable report amendment was drafted")
    _audit(db, user, row, request, "amend", "pathology_report")
    db.commit()
    db.refresh(row)
    return _serialize(row, db, include_report=True)
