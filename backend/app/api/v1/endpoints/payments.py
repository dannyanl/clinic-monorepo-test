from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.audit import log_activity
from app.core.permissions import Role
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Patient, Payment, PaymentProvider, User
from app.schemas import PaymentCreate, PaymentOut
from app.services.payment_service import create_payment, mark_paid

router = APIRouter()


def _can_access_appointment(user: User, appt: Appointment, db: Session) -> bool:
    """True when the user may see/pay this appointment:
    - patient: the appointment belongs to their patient record
    - staff: appointment tenant is inside their clinic scope
    """
    if user.role == "patient":
        return (
            appt.patient_id is not None
            and db.query(Patient).filter(
                Patient.id == appt.patient_id, Patient.user_id == user.id,
            ).first() is not None
        )
    return appt.tenant_id in tenant_scope_ids(user, db)


@router.post("", response_model=PaymentOut, status_code=201,
            dependencies=[Depends(require_permission("payments", "write",
                            Role.ADMIN, Role.RECEPTIONIST, Role.PATIENT))])
def start_payment(payload: PaymentCreate, request: Request,
                  user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    appt = db.get(Appointment, payload.appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    if not _can_access_appointment(user, appt, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    if db.query(Payment).filter(Payment.appointment_id == appt.id).first():
        raise HTTPException(409, "Payment already exists")
    try:
        provider = PaymentProvider(payload.provider)
    except ValueError:
        raise HTTPException(400, "Invalid provider")
    p = create_payment(
        db, appointment_id=appt.id, amount=payload.amount, currency=payload.currency,
        provider=provider, success_url=payload.success_url or "",
        cancel_url=payload.cancel_url or "",
    )
    log_activity(db, user_id=user.id, action="payment.create",
                 entity="payment", entity_id=p.id, request=request)
    return p


@router.get("/appointment/{appt_id}", response_model=PaymentOut,
           dependencies=[Depends(require_permission("payments", "read",
                           Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.PATIENT))])
def get_payment(appt_id: int, db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    appt = db.get(Appointment, appt_id)
    if not appt:
        raise HTTPException(404, "Not found")
    if not _can_access_appointment(user, appt, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    p = db.query(Payment).filter(Payment.appointment_id == appt_id).first()
    if not p:
        raise HTTPException(404, "Not found")
    return p


@router.post("/{payment_id}/mark-paid", response_model=PaymentOut,
             dependencies=[Depends(require_permission("payments", "write",
                             "admin", "receptionist"))])
def manual_mark_paid(payment_id: int, request: Request,
                     user: User = Depends(get_current_active_user),
                     db: Session = Depends(get_db)):
    p = db.get(Payment, payment_id)
    if not p:
        raise HTTPException(404, "Not found")
    appt = db.get(Appointment, p.appointment_id)
    if appt is None or not _can_access_appointment(user, appt, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    mark_paid(db, payment_id)
    log_activity(db, user_id=user.id, action="payment.mark_paid",
                 entity="payment", entity_id=p.id, request=request)
    return p
