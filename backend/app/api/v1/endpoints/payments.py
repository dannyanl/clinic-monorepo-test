from urllib.parse import urljoin, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.audit import log_activity
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.permissions import Role
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, Patient, Payment, PaymentProvider, PaymentStatus, User
from app.schemas import PaymentCreate, PaymentOut
from app.services.payment_service import create_payment, mark_paid

router = APIRouter()


def _can_access_appointment(user: User, appt: Appointment, db: Session) -> bool:
    """True when the user may see/pay this appointment."""
    if user.role == "patient":
        return (
            appt.patient_id is not None
            and db.query(Patient).filter(
                Patient.id == appt.patient_id, Patient.user_id == user.id,
            Patient.tenant_id == user.tenant_id, Patient.deleted_at.is_(None),
            ).first() is not None
        )
    if user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
        ).first()
        return (
            doctor is not None and appt.doctor_id == doctor.id
            and appt.tenant_id == user.tenant_id
        )
    return appt.tenant_id in tenant_scope_ids(user, db)


def _appointment_integrity_ok(appt: Appointment) -> bool:
    return bool(
        appt.patient and appt.patient.deleted_at is None and appt.patient.user
        and appt.patient.user.deleted_at is None
        and appt.patient.user.tenant_id == appt.patient.tenant_id
        and appt.patient.tenant_id == appt.tenant_id
        and appt.doctor and appt.doctor.tenant_id == appt.tenant_id
    )


def _provider_is_configured(provider: PaymentProvider) -> bool:
    if provider == PaymentProvider.STRIPE:
        return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_WEBHOOK_SECRET)
    if provider == PaymentProvider.MERCADOPAGO:
        return bool(settings.MERCADOPAGO_ACCESS_TOKEN and settings.MERCADOPAGO_WEBHOOK_SECRET)
    if provider == PaymentProvider.PAYPAL:
        return bool(settings.PAYPAL_CLIENT_ID and settings.PAYPAL_CLIENT_SECRET and settings.PAYPAL_WEBHOOK_ID)
    return True


def _allowed_return_origins() -> set[tuple[str, str, int | None]]:
    configured = [settings.PUBLIC_FRONTEND_URL, *(settings.BACKEND_CORS_ORIGINS or [])]
    origins: set[tuple[str, str, int | None]] = set()
    for value in configured:
        try:
            parsed = urlsplit(value.strip())
            if parsed.scheme in {"http", "https"} and parsed.hostname:
                origins.add((parsed.scheme.lower(), parsed.hostname.lower(), parsed.port))
        except (AttributeError, ValueError):
            continue
    return origins


def _validated_return_url(value: str | None, fallback_path: str) -> str:
    base = settings.PUBLIC_FRONTEND_URL.rstrip("/") + "/"
    candidate = value or fallback_path
    if not isinstance(candidate, str) or not candidate or len(candidate) > 2048:
        raise HTTPException(400, "Invalid payment return URL")
    if any(ord(char) < 32 for char in candidate) or chr(92) in candidate:
        raise HTTPException(400, "Invalid payment return URL")
    # Relative paths are resolved only against the configured frontend origin.
    if candidate.startswith("//"):
        raise HTTPException(400, "Payment return URL must use an allowed origin")
    parsed = urlsplit(urljoin(base, candidate))
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(400, "Invalid payment return URL")
    if parsed.username or parsed.password or parsed.fragment:
        raise HTTPException(400, "Invalid payment return URL")
    try:
        origin = (parsed.scheme.lower(), parsed.hostname.lower(), parsed.port)
    except ValueError as exc:
        raise HTTPException(400, "Invalid payment return URL") from exc
    if origin not in _allowed_return_origins():
        raise HTTPException(400, "Payment return URL origin is not allowed")
    return parsed.geturl()


@router.post("", response_model=PaymentOut, status_code=201,
            dependencies=[Depends(require_permission("payments", "write",
                            Role.ADMIN, Role.RECEPTIONIST, Role.PATIENT))])
def start_payment(payload: PaymentCreate, request: Request,
                  user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    # Use an advisory lock so payment creation serializes without conflicting
    # with the payment row's foreign-key lock on appointments.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('clinix:appointment-payment'), :appointment_id)"),
            {"appointment_id": int(payload.appointment_id)},
        )
    appt = db.get(Appointment, payload.appointment_id)
    if not appt:
        raise HTTPException(404, "Appointment not found")
    if not _appointment_integrity_ok(appt):
        raise HTTPException(404, "Appointment not found")
    if not _can_access_appointment(user, appt, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    if appt.status == AppointmentStatus.CANCELLED.value or appt.deleted_at is not None:
        raise HTTPException(409, "Cannot pay a cancelled appointment")
    if db.query(Payment).filter(Payment.appointment_id == appt.id).first():
        raise HTTPException(409, "Payment already exists")

    try:
        provider = PaymentProvider(payload.provider)
    except ValueError:
        raise HTTPException(400, "Invalid provider")
    if not _provider_is_configured(provider):
        raise HTTPException(503, "Selected payment provider is not configured")

    doctor = db.get(Doctor, appt.doctor_id)
    if not doctor:
        raise HTTPException(409, "Appointment doctor is unavailable")
    amount = doctor.consultation_fee
    currency = (doctor.consultation_currency or "").upper()
    if amount is None or amount <= 0:
        raise HTTPException(409, "Doctor consultation fee is not configured")
    if len(currency) != 3 or not currency.isalpha() or not currency.isascii():
        raise HTTPException(409, "Doctor consultation currency is invalid")

    success_url = _validated_return_url(payload.success_url, "payments/success")
    cancel_url = _validated_return_url(payload.cancel_url, "payments/cancel")
    try:
        p = create_payment(
            db, appointment_id=appt.id, amount=amount, currency=currency,
            provider=provider, success_url=success_url,
            cancel_url=cancel_url, commit=False,
        )
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(502, str(exc)) from exc
    log_phi(db, user_id=user.id, patient_id=appt.patient_id, action="create",
            resource="payment", resource_id=p.id, tenant_id=appt.tenant_id, request=request)
    log_activity(db, user_id=user.id, action="payment.create",
                 entity="payment", entity_id=p.id, request=request)
    return p


@router.get("", response_model=list[PaymentOut],
           dependencies=[Depends(require_permission("payments", "read",
                           Role.ADMIN, Role.RECEPTIONIST))])
def list_payments(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
    status: str | None = None,
    page: int = 1,
    page_size: int = 50,
):
    if page < 1 or page_size < 1 or page_size > 200:
        raise HTTPException(400, "Invalid pagination")
    query = (
        db.query(Payment)
        .join(Appointment, Appointment.id == Payment.appointment_id)
        .join(Patient, Appointment.patient_id == Patient.id)
        .join(Doctor, Appointment.doctor_id == Doctor.id)
        .filter(
            Appointment.tenant_id.in_(tenant_scope_ids(user, db)),
            Appointment.deleted_at.is_(None),
            Patient.deleted_at.is_(None),
            Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
            Patient.tenant_id == Appointment.tenant_id,
            Doctor.tenant_id == Appointment.tenant_id,
        )
    )
    if status:
        if status not in {item.value for item in PaymentStatus}:
            raise HTTPException(400, "Invalid payment status")
        query = query.filter(Payment.status == status)
    rows = query.order_by(Payment.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size).all()
    log_phi_batch(
        db, user_id=user.id, action="read", resource="payment",
        request=request,
        accesses=[
            {"patient_id": row.appointment.patient_id,
             "tenant_id": row.appointment.tenant_id, "resource_id": row.id}
            for row in rows
        ],
    )
    return rows


@router.get("/appointment/{appt_id}", response_model=PaymentOut,
           dependencies=[Depends(require_permission("payments", "read",
                           Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR, Role.PATIENT))])
def get_payment(appt_id: int, request: Request, db: Session = Depends(get_db),
                user: User = Depends(get_current_active_user)):
    appt = db.get(Appointment, appt_id)
    if not appt or appt.deleted_at is not None or not _appointment_integrity_ok(appt):
        raise HTTPException(404, "Not found")
    if not _can_access_appointment(user, appt, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    p = db.query(Payment).filter(Payment.appointment_id == appt_id).first()
    if not p:
        raise HTTPException(404, "Not found")
    log_phi(db, user_id=user.id, patient_id=appt.patient_id, action="read",
            resource="payment", resource_id=p.id, tenant_id=appt.tenant_id,
            request=request)
    return p


@router.post("/{payment_id}/mark-paid", response_model=PaymentOut,
             dependencies=[Depends(require_permission("payments", "write",
                             "admin", "receptionist"))])
def manual_mark_paid(payment_id: int, request: Request,
                     user: User = Depends(get_current_active_user),
                     db: Session = Depends(get_db)):
    p = db.query(Payment).filter(Payment.id == payment_id).with_for_update().first()
    if not p:
        raise HTTPException(404, "Not found")
    appt = db.get(Appointment, p.appointment_id)
    if appt is None or not _appointment_integrity_ok(appt) or not _can_access_appointment(user, appt, db):
        raise HTTPException(403, "Access denied: wrong clinic")
    if appt.deleted_at is not None or appt.status == AppointmentStatus.CANCELLED.value:
        raise HTTPException(409, "Cannot settle a cancelled appointment")
    if p.provider != PaymentProvider.MANUAL.value:
        raise HTTPException(409, "Only manual payments can be marked paid by staff")
    if p.status != PaymentStatus.PENDING.value:
        raise HTTPException(409, "Only pending payments can be marked paid")
    mark_paid(db, payment_id, commit=False)
    log_phi(db, user_id=user.id, patient_id=appt.patient_id, action="update",
            resource="payment", resource_id=p.id, tenant_id=appt.tenant_id,
            request=request)
    log_activity(db, user_id=user.id, action="payment.mark_paid",
                 entity="payment", entity_id=p.id, request=request)
    return p
