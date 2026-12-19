import hashlib
import hmac
import json
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.logging import log
from app.core.phi_audit import log_phi
from app.database.database import get_db
from app.models import Appointment, Payment, PaymentProvider, PaymentStatus, WebhookEvent

router = APIRouter()


def _audit_webhook_payment(db: Session, payment: Payment, request: Request) -> None:
    appointment = db.get(Appointment, payment.appointment_id)
    if appointment is None:
        db.commit()
        return
    log_phi(
        db, user_id=None, patient_id=appointment.patient_id, action="update",
        resource="payment_webhook", resource_id=payment.id,
        tenant_id=appointment.tenant_id, request=request,
    )


def _paypal_api_base_url() -> str:
    return (
        "https://api-m.paypal.com"
        if (settings.ENVIRONMENT or "").strip().lower() in ("production", "prod")
        else "https://api-m.sandbox.paypal.com"
    )


async def _verify_paypal_signature(request: Request, event: dict) -> None:
    """Verify a PayPal webhook using PayPal's authoritative verification API."""
    if not (
        settings.PAYPAL_CLIENT_ID
        and settings.PAYPAL_CLIENT_SECRET
        and settings.PAYPAL_WEBHOOK_ID
    ):
        raise HTTPException(503, "PayPal webhook verification is not configured")

    headers = {
        "transmission_id": request.headers.get("paypal-transmission-id"),
        "transmission_time": request.headers.get("paypal-transmission-time"),
        "transmission_sig": request.headers.get("paypal-transmission-sig"),
        "cert_url": request.headers.get("paypal-cert-url"),
        "auth_algo": request.headers.get("paypal-auth-algo"),
    }
    if not all(headers.values()):
        raise HTTPException(400, "Missing PayPal signature headers")

    base_url = _paypal_api_base_url()
    timeout = httpx.Timeout(15.0, connect=5.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            token_response = await client.post(
                f"{base_url}/v1/oauth2/token",
                auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET),
                headers={"Accept": "application/json"},
                data={"grant_type": "client_credentials"},
            )
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
            if not access_token:
                raise ValueError("PayPal did not return an access token")

            verification_response = await client.post(
                f"{base_url}/v1/notifications/verify-webhook-signature",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json={
                    **headers,
                    "webhook_id": settings.PAYPAL_WEBHOOK_ID,
                    "webhook_event": event,
                },
            )
            verification_response.raise_for_status()
            verification = verification_response.json()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.exception("paypal_signature_verification_failed", error=str(exc))
        raise HTTPException(502, "Could not verify PayPal webhook") from exc

    if verification.get("verification_status") != "SUCCESS":
        raise HTTPException(400, "Invalid PayPal webhook signature")


def _claim_event(db: Session, provider: PaymentProvider, event_id: str, event_type: str) -> bool:
    """Reserve an event in the same transaction as its payment state change."""
    if not event_id or len(event_id) > 255:
        raise HTTPException(400, "Invalid webhook event identifier")
    db.add(WebhookEvent(
        provider=provider.value,
        event_id=event_id,
        event_type=(event_type or "unknown")[:128],
    ))
    try:
        db.flush()
        return True
    except IntegrityError:
        db.rollback()
        return False


def _transition(payment: Payment, target: PaymentStatus) -> bool:
    """Apply only safe forward payment transitions; never resurrect a failed/refunded payment."""
    current = PaymentStatus(payment.status)
    if current == target:
        return False
    allowed = {
        PaymentStatus.PENDING: {PaymentStatus.PAID, PaymentStatus.FAILED},
        PaymentStatus.PAID: {
            PaymentStatus.PARTIALLY_REFUNDED, PaymentStatus.REFUNDED, PaymentStatus.DISPUTED,
        },
        PaymentStatus.PARTIALLY_REFUNDED: {
            PaymentStatus.REFUNDED, PaymentStatus.DISPUTED,
        },
        PaymentStatus.DISPUTED: {
            PaymentStatus.PAID, PaymentStatus.PARTIALLY_REFUNDED,
            PaymentStatus.REFUNDED, PaymentStatus.CHARGEBACK,
        },
        PaymentStatus.FAILED: set(),
        PaymentStatus.REFUNDED: set(),
        PaymentStatus.CHARGEBACK: set(),
    }
    if target not in allowed[current]:
        return False
    payment.status = target.value
    return True


def _decimal(value, message: str) -> Decimal:
    try:
        result = Decimal(str(value))
        if not result.is_finite():
            raise InvalidOperation
        return result
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise HTTPException(400, message) from exc


@router.post("/stripe", status_code=200)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    body = await request.body()
    if not settings.STRIPE_WEBHOOK_SECRET or not stripe_signature:
        raise HTTPException(400, "Webhook not configured or missing signature")
    try:
        import stripe  # type: ignore

        event = stripe.Webhook.construct_event(
            payload=body,
            sig_header=stripe_signature,
            secret=settings.STRIPE_WEBHOOK_SECRET,
        )
    except Exception as exc:
        log.exception("stripe_signature_invalid", error=str(exc))
        raise HTTPException(400, "Invalid signature") from exc

    event_id = str(event.get("id") or "")
    event_type = str(event.get("type") or "unknown")
    if not _claim_event(db, PaymentProvider.STRIPE, event_id, event_type):
        return {"received": True, "duplicate": True}

    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata", {}) or {}
    payment_id = meta.get("payment_id")
    if payment_id:
        try:
            payment_id = int(payment_id)
        except (TypeError, ValueError):
            payment_id = None

    payment = None
    if payment_id is not None:
        payment = db.query(Payment).filter(
            Payment.id == payment_id,
            Payment.provider == PaymentProvider.STRIPE.value,
        ).with_for_update().first()
        if payment:
            if str(obj.get("id") or "") != str(payment.provider_ref or ""):
                raise HTTPException(400, "Stripe Checkout Session does not match payment")
            if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
                if obj.get("payment_status") == "paid":
                    amount = _decimal(obj.get("amount_total"), "Invalid Stripe payment amount") / Decimal("100")
                    currency = str(obj.get("currency") or "").upper()
                    if amount != Decimal(str(payment.amount)) or currency != payment.currency.upper():
                        raise HTTPException(400, "Stripe payment does not match expected amount")
                    transaction_ref = obj.get("payment_intent")
                    if isinstance(transaction_ref, dict):
                        transaction_ref = transaction_ref.get("id")
                    if transaction_ref:
                        payment.provider_transaction_ref = str(transaction_ref)
                    _transition(payment, PaymentStatus.PAID)
            elif event_type in ("checkout.session.async_payment_failed", "checkout.session.expired"):
                _transition(payment, PaymentStatus.FAILED)

    elif event_type == "charge.refunded":
        transaction_ref = obj.get("payment_intent")
        payment = db.query(Payment).filter(
            Payment.provider == PaymentProvider.STRIPE.value,
            Payment.provider_transaction_ref == str(transaction_ref or ""),
        ).with_for_update().first()
        if payment:
            original = _decimal(obj.get("amount"), "Invalid Stripe charge amount")
            refunded = _decimal(obj.get("amount_refunded"), "Invalid Stripe refund amount")
            currency = str(obj.get("currency") or "").upper()
            expected_minor = Decimal(str(payment.amount)) * Decimal("100")
            if original != expected_minor or refunded > original or currency != payment.currency.upper():
                raise HTTPException(400, "Stripe refund does not match expected payment")
            target = PaymentStatus.REFUNDED if refunded == original else PaymentStatus.PARTIALLY_REFUNDED
            _transition(payment, target)

    elif event_type in ("charge.dispute.created", "charge.dispute.closed"):
        transaction_ref = obj.get("payment_intent")
        payment = db.query(Payment).filter(
            Payment.provider == PaymentProvider.STRIPE.value,
            Payment.provider_transaction_ref == str(transaction_ref or ""),
        ).with_for_update().first()
        if payment:
            amount = _decimal(obj.get("amount"), "Invalid Stripe dispute amount")
            currency = str(obj.get("currency") or "").upper()
            if amount > Decimal(str(payment.amount)) * Decimal("100") or currency != payment.currency.upper():
                raise HTTPException(400, "Stripe dispute does not match expected payment")
            if event_type == "charge.dispute.created":
                _transition(payment, PaymentStatus.DISPUTED)
            elif obj.get("status") == "won":
                _transition(payment, PaymentStatus.PAID)
            elif obj.get("status") == "lost":
                _transition(payment, PaymentStatus.CHARGEBACK)
    if payment is not None:
        _audit_webhook_payment(db, payment, request)
    else:
        db.commit()
    return {"received": True}


def _verify_mercadopago_signature(request: Request, data_id: str | None) -> None:
    """Validate MercadoPago's x-signature HMAC before trusting the notification."""
    secret = settings.MERCADOPAGO_WEBHOOK_SECRET
    signature_header = request.headers.get("x-signature")
    request_id = request.headers.get("x-request-id")
    if not secret:
        raise HTTPException(503, "MercadoPago webhook signature is not configured")
    if not signature_header or not request_id or not data_id:
        raise HTTPException(401, "Missing MercadoPago signature data")

    signature_parts: dict[str, str] = {}
    for part in signature_header.split(","):
        key, separator, value = part.strip().partition("=")
        if not separator or not key or not value or key in signature_parts:
            raise HTTPException(401, "Invalid MercadoPago signature header")
        signature_parts[key] = value

    timestamp = signature_parts.get("ts")
    received_hash = signature_parts.get("v1")
    if not timestamp or not timestamp.isdigit() or not received_hash:
        raise HTTPException(401, "Invalid MercadoPago signature header")
    if len(received_hash) != 64:
        raise HTTPException(401, "Invalid MercadoPago signature header")

    manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{timestamp};"
    expected_hash = hmac.new(
        secret.encode("utf-8"),
        manifest.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash.lower()):
        raise HTTPException(401, "Invalid MercadoPago webhook signature")


@router.post("/mercadopago", status_code=200)
async def mercadopago_webhook(request: Request, db: Session = Depends(get_db)):
    if not settings.MERCADOPAGO_ACCESS_TOKEN:
        raise HTTPException(503, "MercadoPago not configured")
    payment_id_mp = request.query_params.get("data.id")
    _verify_mercadopago_signature(request, payment_id_mp)
    try:
        data = await request.json()
    except Exception as exc:
        raise HTTPException(400, "Invalid JSON payload") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "Invalid JSON payload")

    payload_payment_id = (data.get("data") or {}).get("id")
    if payload_payment_id is not None and str(payload_payment_id).lower() != str(payment_id_mp).lower():
        raise HTTPException(401, "MercadoPago payment ID does not match signed notification")
    topic = str(data.get("type") or request.query_params.get("type") or "unknown")
    action = str(data.get("action") or "update")
    created = str(data.get("date_created") or "")
    event_id = f"{topic}:{payment_id_mp}:{action}:{created}"
    if not _claim_event(db, PaymentProvider.MERCADOPAGO, event_id, topic):
        return {"received": True, "duplicate": True}

    payment = None
    if topic == "payment" and payment_id_mp:
        try:
            import mercadopago  # type: ignore

            sdk = mercadopago.SDK(settings.MERCADOPAGO_ACCESS_TOKEN)
            response = sdk.payment().get(payment_id_mp)
            if response.get("status") not in (None, 200):
                raise RuntimeError("MercadoPago payment lookup failed")
            info = response.get("response", {})
            external_ref = info.get("external_reference")
            if external_ref:
                try:
                    payment_id = int(external_ref)
                except (TypeError, ValueError):
                    raise HTTPException(400, "Invalid MercadoPago external reference")
                payment = db.query(Payment).filter(
                    Payment.id == payment_id,
                    Payment.provider == PaymentProvider.MERCADOPAGO.value,
                ).with_for_update().first()
                if payment:
                    received_amount = _decimal(info.get("transaction_amount"), "Invalid MercadoPago amount")
                    received_currency = str(info.get("currency_id") or "").upper()
                    if received_amount != Decimal(str(payment.amount)) or received_currency != payment.currency.upper():
                        raise HTTPException(400, "MercadoPago payment does not match expected amount")
                    if info.get("status") == "approved":
                        payment.provider_ref = str(payment_id_mp)
                        _transition(payment, PaymentStatus.PAID)
                    elif info.get("status") in ("rejected", "cancelled"):
                        _transition(payment, PaymentStatus.FAILED)
                    elif info.get("status") in ("refunded", "charged_back"):
                        _transition(payment, PaymentStatus.REFUNDED)
        except HTTPException:
            raise
        except (InvalidOperation, TypeError, ValueError) as exc:
            log.exception("mp_webhook_invalid_payment_data", error=str(exc))
            raise HTTPException(400, "Invalid MercadoPago payment data") from exc
        except Exception as exc:
            log.exception("mp_webhook_failed", error=str(exc))
            raise HTTPException(502, "Could not verify MercadoPago payment") from exc
    if payment is not None:
        _audit_webhook_payment(db, payment, request)
    else:
        db.commit()
    return {"received": True}


@router.post("/paypal", status_code=200)
async def paypal_webhook(request: Request, db: Session = Depends(get_db)):
    """Verify PayPal's signed event and reconcile the capture state."""
    try:
        data = await request.json()
    except Exception as exc:
        raise HTTPException(400, "Invalid JSON payload") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "Invalid JSON payload")

    await _verify_paypal_signature(request, data)
    event_type = str(data.get("event_type") or "unknown")
    event_id = str(data.get("id") or hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest())
    if not _claim_event(db, PaymentProvider.PAYPAL, event_id, event_type):
        return {"received": True, "duplicate": True}

    resource = data.get("resource") or {}
    related_ids = (resource.get("supplementary_data") or {}).get("related_ids") or {}
    order_id = related_ids.get("order_id")
    custom_id = resource.get("custom_id")
    payment = None
    if custom_id:
        try:
            payment = db.query(Payment).filter(
                Payment.id == int(custom_id),
                Payment.provider == PaymentProvider.PAYPAL.value,
            ).with_for_update().first()
        except (TypeError, ValueError):
            payment = None
    if payment is None and order_id:
        payment = db.query(Payment).filter(
            Payment.provider == PaymentProvider.PAYPAL.value,
            Payment.provider_ref == str(order_id),
        ).with_for_update().first()

    if payment:
        if order_id and payment.provider_ref and str(order_id) != str(payment.provider_ref):
            raise HTTPException(400, "PayPal order does not match payment")
        if event_type == "PAYMENT.CAPTURE.COMPLETED":
            amount_data = resource.get("amount") or {}
            received_amount = _decimal(amount_data.get("value"), "Invalid PayPal capture amount")
            received_currency = str(amount_data.get("currency_code") or "").upper()
            if received_amount != Decimal(str(payment.amount)) or received_currency != payment.currency.upper():
                raise HTTPException(400, "PayPal capture does not match expected payment")
            _transition(payment, PaymentStatus.PAID)
        elif event_type == "PAYMENT.CAPTURE.DENIED":
            _transition(payment, PaymentStatus.FAILED)
        elif event_type == "PAYMENT.CAPTURE.REFUNDED":
            amount_data = resource.get("amount") or {}
            refunded_amount = _decimal(amount_data.get("value"), "Invalid PayPal refund amount")
            refunded_currency = str(amount_data.get("currency_code") or "").upper()
            if refunded_amount != Decimal(str(payment.amount)) or refunded_currency != payment.currency.upper():
                raise HTTPException(409, "Partial PayPal refunds require manual reconciliation")
            _transition(payment, PaymentStatus.REFUNDED)

    if payment is not None:
        _audit_webhook_payment(db, payment, request)
    else:
        db.commit()
    return {"received": True}
