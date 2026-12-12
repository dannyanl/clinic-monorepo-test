
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Patient, User

router = APIRouter()


@router.get("/patients",
           dependencies=[Depends(require_permission("admin", "read", "admin"))])
def list_deleted_patients(request: Request, user: User = Depends(get_current_active_user),
                          db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    rows = db.query(Patient).options(joinedload(Patient.user))\
        .filter(Patient.deleted_at.isnot(None), Patient.tenant_id.in_(ids)).all()
    log_phi_batch(
        db, user_id=user.id, action="read", resource="deleted_patient",
        request=request,
        accesses=[
            {"patient_id": p.id, "tenant_id": p.tenant_id, "resource_id": p.id}
            for p in rows
        ],
    )
    return [{"id": p.id, "name": p.user.full_name if p.user else "",
             "deleted_at": p.deleted_at} for p in rows]


@router.post("/patients/{pid}/restore",
           dependencies=[Depends(require_permission("admin", "write", "admin"))])
def restore_patient(pid: int, request: Request, user: User = Depends(get_current_active_user),
                    db: Session = Depends(get_db)):
    p = db.get(Patient, pid)
    if not p:
        raise HTTPException(404, "Not found")
    block_superadmin_phi(user)
    if p.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    p.deleted_at = None
    if p.user:
        p.user.deleted_at = None
    log_phi(db, user_id=user.id, patient_id=p.id, action="update",
            resource="patient_restore", resource_id=p.id,
            tenant_id=p.tenant_id, request=request)
    db.commit()
    return {"detail": "restored"}


@router.get("/appointments",
           dependencies=[Depends(require_permission("admin", "read", "admin"))])
def list_deleted_appts(request: Request, user: User = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    rows = db.query(Appointment).join(
        Patient, Appointment.patient_id == Patient.id
    ).filter(
        Appointment.deleted_at.isnot(None),
        Appointment.tenant_id.in_(ids),
        Patient.tenant_id == Appointment.tenant_id,
    ).all()
    log_phi_batch(
        db, user_id=user.id, action="read", resource="deleted_appointment",
        request=request,
        accesses=[
            {"patient_id": a.patient_id, "tenant_id": a.tenant_id, "resource_id": a.id}
            for a in rows
        ],
    )
    return [{"id": a.id, "starts_at": a.starts_at, "deleted_at": a.deleted_at} for a in rows]


@router.post("/appointments/{aid}/restore",
           dependencies=[Depends(require_permission("admin", "write", "admin"))])
def restore_appt(aid: int, request: Request, user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)):
    a = db.query(Appointment).join(
        Patient, Appointment.patient_id == Patient.id
    ).filter(
        Appointment.id == aid,
        Patient.tenant_id == Appointment.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not a:
        raise HTTPException(404, "Not found")
    block_superadmin_phi(user)
    if a.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    a.deleted_at = None
    log_phi(db, user_id=user.id, patient_id=a.patient_id, action="update",
            resource="appointment_restore", resource_id=a.id,
            tenant_id=a.tenant_id, request=request)
    db.commit()
    return {"detail": "restored"}
