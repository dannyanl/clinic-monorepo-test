from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, Patient, User
from app.services import signed_links
from app.services.ical_service import doctor_calendar

router = APIRouter()


@router.get("/doctor/{doctor_id}.ics")
def doctor_ics(doctor_id: int, token: str, db: Session = Depends(get_db)):
    try:
        data = signed_links.verify(token, salt="cal.doctor")
    except ValueError as e:
        raise HTTPException(403, str(e))
    if int(data.get("doctor_id", 0)) != doctor_id:
        raise HTTPException(403, "Token mismatch")

    doctor = db.get(Doctor, doctor_id, options=[joinedload(Doctor.user)])
    if not doctor or not doctor.user or not doctor.user.is_active:
        raise HTTPException(404, "Not found")

    horizon = datetime.now(timezone.utc) - timedelta(days=30)
    appts = db.query(Appointment).options(
        joinedload(Appointment.patient).joinedload(Patient.user),
    ).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.tenant_id == doctor.tenant_id,
        Appointment.starts_at >= horizon,
        Appointment.status != AppointmentStatus.CANCELLED.value,
        Appointment.deleted_at.is_(None),
    ).all()

    serialized = [{
        "starts_at": a.starts_at, "ends_at": a.ends_at,
        # Calendar subscriptions are bearer links; never embed patient identity,
        # clinical reasons, or private telemedicine URLs in the public feed.
        "patient_name": "Ocupado",
        "reason": "",
        "telemedicine_url": None,
    } for a in appts]
    body = doctor_calendar(doctor.user.full_name, serialized)
    return Response(body, media_type="text/calendar", headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


@router.get("/doctor/{doctor_id}/subscribe-url")
def subscribe_url(
    doctor_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    doctor = db.get(Doctor, doctor_id)
    if not doctor or not doctor.user or not doctor.user.is_active:
        raise HTTPException(404, "Not found")
    require_permission("appointments", "read", Role.ADMIN, Role.DOCTOR)(user, db)
    if user.role == Role.DOCTOR:
        own = db.query(Doctor.id).filter(
            Doctor.id == doctor_id, Doctor.user_id == user.id,
            Doctor.tenant_id == user.tenant_id,
        ).first()
        if not own:
            raise HTTPException(404, "Not found")
    elif doctor.tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(404, "Not found")
    token = signed_links.make({"doctor_id": doctor_id}, salt="cal.doctor")
    return {"url": f"/api/v1/calendar/doctor/{doctor_id}.ics?token={token}"}
