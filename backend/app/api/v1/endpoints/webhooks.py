import json
from decimal import Decimal, InvalidOperation

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.logging import log
from app.database.database import get_db
from app.models import Payment, PaymentProvider, PaymentStatus

router = APIRouter()


def _paypal_api_base_url() -> str:
    return (
        "https://api-m.paypal.com"
        if settings.ENVIRONMENT == "production"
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

    if event["type"] in ("checkout.session.completed", "payment_intent.succeeded"):
        obj = event["data"]["object"]
        meta = obj.get("metadata", {}) or {}
        payment_id = meta.get("payment_id")
        if payment_id:
            try:
                p = db.get(Payment, int(payment_id))
            except (TypeError, ValueError):
                p = None
            if p and p.provider == PaymentProvider.STRIPE.value:
                p.status = PaymentStatus.PAID.value
                p.provider_ref = obj.get("id")
                db.commit()
    return {"received": True}


@router.post("/mercadopago", status_code=200)
async def mercadopago_webhook(request: Request, db: Session = Depends(get_db)):
    if not settings.MERCADOPAGO_ACCESS_TOKEN:
        raise HTTPException(503, "MercadoPago not configured")
    body = await request.body()
    try:
        data = json.loads(body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "Invalid JSON payload")

    payment_id_mp = (data.get("data") or {}).get("id") or request.query_params.get("data.id")
    topic = data.get("type") or request.query_params.get("type")
    if topic == "payment" and payment_id_mp:
        try:
            import mercadopago  # type: ignore

            sdk = mercadopago.SDK(settings.MERCADOPAGO_ACCESS_TOKEN)
            info = sdk.payment().get(payment_id_mp).get("response", {})
            external_ref = info.get("external_reference")
            if external_ref and info.get("status") == "approved":
                p = db.get(Payment, int(external_ref))
                if p and p.provider == PaymentProvider.MERCADOPAGO.value:
                    expected_amount = Decimal(str(p.amount))
                    received_amount = Decimal(str(info.get("transaction_amount")))
                    received_currency = info.get("currency_id")
                    if expected_amount == received_amount and p.currency.upper() == str(received_currency).upper():
                        p.status = PaymentStatus.PAID.value
                        p.provider_ref = str(payment_id_mp)
                        db.commit()
        except (InvalidOperation, TypeError, ValueError) as exc:
            log.exception("mp_webhook_invalid_payment_data", error=str(exc))
            raise HTTPException(400, "Invalid MercadoPago payment data") from exc
        except Exception as exc:
            log.exception("mp_webhook_failed", error=str(exc))
            raise HTTPException(502, "Could not verify MercadoPago payment") from exc
    return {"received": True}


@router.post("/paypal", status_code=200)
async def paypal_webhook(request: Request, db: Session = Depends(get_db)):
    """Verify PayPal's signed event and reconcile the captured payment."""
    try:
        data = await request.json()
    except Exception as exc:
        raise HTTPException(400, "Invalid JSON payload") from exc
    if not isinstance(data, dict):
        raise HTTPException(400, "Invalid JSON payload")

    await _verify_paypal_signature(request, data)

    event_type = data.get("event_type", "")
    if event_type == "PAYMENT.CAPTURE.COMPLETED":
        resource = data.get("resource") or {}
        related_ids = (resource.get("supplementary_data") or {}).get("related_ids") or {}
        order_id = related_ids.get("order_id")
        custom_id = resource.get("custom_id")

        payment = None
        if custom_id:
            try:
                candidate = db.get(Payment, int(custom_id))
                if candidate and candidate.provider == PaymentProvider.PAYPAL.value:
                    payment = candidate
            except (TypeError, ValueError):
                pass
        if payment is None and order_id:
            payment = db.query(Payment).filter(
                Payment.provider == PaymentProvider.PAYPAL.value,
                Payment.provider_ref == str(order_id),
            ).first()

        if payment:
            amount_data = resource.get("amount") or {}
            try:
                received_amount = Decimal(str(amount_data.get("value")))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise HTTPException(400, "Invalid PayPal capture amount") from exc
            received_currency = str(amount_data.get("currency_code") or "").upper()
            if received_amount != Decimal(str(payment.amount)) or received_currency != payment.currency.upper():
                raise HTTPException(400, "PayPal capture does not match the expected payment")
            if payment.status != PaymentStatus.PAID.value:
                payment.status = PaymentStatus.PAID.value
                db.commit()
                log.info("paypal_payment_marked_paid", payment_id=payment.id)

    return {"received": True}
