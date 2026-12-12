from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.phi_audit import log_phi_batch
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, Patient, User

router = APIRouter()


@router.get("/today",
           dependencies=[Depends(require_permission("appointments", "read",
                           Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR))])
def today(request: Request, user: User = Depends(get_current_active_user),
          db: Session = Depends(get_db),
          location_id: int | None = Query(None)):
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    ids = tenant_scope_ids(user, db)
    q = db.query(Appointment).options(
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    ).filter(
        Appointment.starts_at >= start, Appointment.starts_at < end,
        Appointment.tenant_id.in_(ids),
        Appointment.deleted_at.is_(None),
        Appointment.patient.has(
            Patient.deleted_at.is_(None)
            & (Patient.tenant_id == Appointment.tenant_id)
            & Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id))
        ),
        Appointment.status.in_([
            AppointmentStatus.CONFIRMED.value, AppointmentStatus.CHECKED_IN.value,
            AppointmentStatus.PENDING.value,
        ]),
    )
    if location_id:
        q = q.filter(Appointment.location_id == location_id)
    rows = q.order_by(Appointment.starts_at).all()
    log_phi_batch(
        db, user_id=user.id, action="read", resource="waiting_room",
        request=request,
        accesses=[
            {"patient_id": row.patient_id, "tenant_id": row.tenant_id, "resource_id": row.id}
            for row in rows
        ],
    )
    return [{
        "id": a.id, "starts_at": a.starts_at, "status": a.status,
        "doctor": a.doctor.user.full_name if a.doctor and a.doctor.user else None,
        "patient": a.patient.user.full_name if a.patient and a.patient.user else None,
    } for a in rows]
