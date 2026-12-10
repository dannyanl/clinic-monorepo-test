
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Patient, User

router = APIRouter()


@router.get("/patients",
           dependencies=[Depends(require_permission("admin", "read", "admin"))])
def list_deleted_patients(user: User = Depends(get_current_active_user),
                          db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    rows = db.query(Patient).options(joinedload(Patient.user))\
        .filter(Patient.deleted_at.isnot(None), Patient.tenant_id.in_(ids)).all()
    return [{"id": p.id, "name": p.user.full_name if p.user else "",
             "deleted_at": p.deleted_at} for p in rows]


@router.post("/patients/{pid}/restore",
           dependencies=[Depends(require_permission("admin", "write", "admin"))])
def restore_patient(pid: int, user: User = Depends(get_current_active_user),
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
    db.commit()
    return {"detail": "restored"}


@router.get("/appointments",
           dependencies=[Depends(require_permission("admin", "read", "admin"))])
def list_deleted_appts(user: User = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    ids = tenant_scope_ids(user, db)
    rows = db.query(Appointment).filter(
        Appointment.deleted_at.isnot(None), Appointment.tenant_id.in_(ids)).all()
    return [{"id": a.id, "starts_at": a.starts_at, "deleted_at": a.deleted_at} for a in rows]


@router.post("/appointments/{aid}/restore",
           dependencies=[Depends(require_permission("admin", "write", "admin"))])
def restore_appt(aid: int, user: User = Depends(get_current_active_user),
                 db: Session = Depends(get_db)):
    a = db.get(Appointment, aid)
    if not a:
        raise HTTPException(404, "Not found")
    block_superadmin_phi(user)
    if a.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    a.deleted_at = None
    db.commit()
    return {"detail": "restored"}
