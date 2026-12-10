from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Patient, User, WaitingListEntry
from app.schemas import WaitingListCreate, WaitingListOut

router = APIRouter()


@router.post("", response_model=WaitingListOut, status_code=201,
            dependencies=[Depends(require_permission("appointments", "write", "patient"))])
def join(payload: WaitingListCreate, user: User = Depends(get_current_active_user),
         db: Session = Depends(get_db)):
    p = db.query(Patient).filter(Patient.user_id == user.id).first()
    if not p:
        raise HTTPException(403, "Patient required")
    entry = WaitingListEntry(patient_id=p.id, tenant_id=p.tenant_id,
                             **payload.model_dump())
    db.add(entry); db.commit(); db.refresh(entry)
    return entry


@router.get("", response_model=list[WaitingListOut],
            dependencies=[Depends(require_permission("appointments", "read",
                            Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR))])
def list_all(user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    ids = tenant_scope_ids(user, db)
    return (db.query(WaitingListEntry).filter(WaitingListEntry.status == "open",
            WaitingListEntry.tenant_id.in_(ids)).all())


@router.delete("/{entry_id}", status_code=204,
            dependencies=[Depends(require_permission("appointments", "write",
                            Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.PATIENT))])
def remove(entry_id: int, user: User = Depends(get_current_active_user),
           db: Session = Depends(get_db)):
    entry = db.get(WaitingListEntry, entry_id)
    if not entry:
        raise HTTPException(404, "Not found")
    if user.role == "patient":
        own = db.query(Patient).filter(Patient.user_id == user.id, Patient.id == entry.patient_id).first()
        if not own:
            raise HTTPException(403, "Forbidden")
    elif entry.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    db.delete(entry); db.commit()
