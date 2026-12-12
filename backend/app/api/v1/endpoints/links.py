from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.phi_audit import log_phi
from app.core.rate_limit import limiter
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus
from app.services import signed_links

router = APIRouter()


@router.get("/appointment/{token}/confirm")
@limiter.limit("30/minute")
def confirm(token: str, request: Request, db: Session = Depends(get_db)):
    try:
        data = signed_links.verify(token, salt="appt.confirm")
        appointment_id = int(data["appt_id"])
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    a = db.query(Appointment).filter(Appointment.id == appointment_id).with_for_update().first()
    if not a or a.deleted_at is not None:
        raise HTTPException(404, "Not found")
    if a.status == AppointmentStatus.CONFIRMED.value:
        return {"detail": "Appointment already confirmed"}
    if a.status != AppointmentStatus.PENDING.value:
        raise HTTPException(409, "Appointment can no longer be confirmed")
    a.status = AppointmentStatus.CONFIRMED.value
    log_phi(db, user_id=None, patient_id=a.patient_id, action="update",
            resource="appointment_confirm_link", resource_id=a.id,
            tenant_id=a.tenant_id, request=request)
    return {"detail": "Appointment confirmed"}


@router.get("/appointment/{token}/cancel")
@limiter.limit("30/minute")
def cancel(token: str, request: Request, db: Session = Depends(get_db)):
    try:
        data = signed_links.verify(token, salt="appt.cancel")
        appointment_id = int(data["appt_id"])
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    a = db.query(Appointment).filter(Appointment.id == appointment_id).with_for_update().first()
    if not a or a.deleted_at is not None:
        raise HTTPException(404, "Not found")
    if a.status == AppointmentStatus.CANCELLED.value:
        return {"detail": "Appointment already cancelled"}
    if a.status not in {AppointmentStatus.PENDING.value, AppointmentStatus.CONFIRMED.value}:
        raise HTTPException(409, "Appointment can no longer be cancelled")
    a.status = AppointmentStatus.CANCELLED.value
    log_phi(db, user_id=None, patient_id=a.patient_id, action="update",
            resource="appointment_cancel_link", resource_id=a.id,
            tenant_id=a.tenant_id, request=request)
    return {"detail": "Appointment cancelled"}
