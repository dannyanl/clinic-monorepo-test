import hashlib
import hmac
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.v1.endpoints import webhooks


def _request(headers: dict[str, str], query: str = "") -> Request:
    raw_headers = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/api/v1/webhooks/mercadopago",
        "headers": raw_headers,
        "query_string": query.encode(),
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
    })


def _valid_headers(secret: str = "test-secret") -> dict[str, str]:
    data_id = "123456"
    request_id = "request-abc"
    timestamp = "1700000000"
    manifest = f"id:{data_id};request-id:{request_id};ts:{timestamp};"
    signature = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return {
        "x-signature": f"ts={timestamp},v1={signature}",
        "x-request-id": request_id,
    }


@pytest.mark.asyncio
async def test_paypal_signature_rejected_when_headers_missing(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_ID", "client")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_SECRET", "secret")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_WEBHOOK_ID", "webhook-id")

    with pytest.raises(HTTPException) as exc:
        await webhooks._verify_paypal_signature(_request({}), {"event_type": "TEST"})

    assert exc.value.status_code == 400


class _Response:
    def __init__(self, payload: dict):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class _FakeAsyncClient:
    def __init__(self, verification_status: str):
        self.verification_status = verification_status
        self.post = AsyncMock(side_effect=self._post)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def _post(self, url: str, **kwargs):
        if url.endswith("/v1/oauth2/token"):
            return _Response({"access_token": "test-access-token"})
        return _Response({"verification_status": self.verification_status})


@pytest.mark.asyncio
async def test_paypal_signature_accepted_only_after_provider_verification(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_ID", "client")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_SECRET", "secret")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_WEBHOOK_ID", "webhook-id")
    fake_client = _FakeAsyncClient("SUCCESS")
    monkeypatch.setattr(webhooks.httpx, "AsyncClient", lambda **kwargs: fake_client)

    await webhooks._verify_paypal_signature(
        _request({
            "PayPal-Transmission-Id": "transmission-id",
            "PayPal-Transmission-Time": "2026-12-09T12:00:00Z",
            "PayPal-Transmission-Sig": "signature",
            "PayPal-Cert-Url": "https://api.paypal.com/cert",
            "PayPal-Auth-Algo": "SHA256withRSA",
        }),
        {"event_type": "PAYMENT.CAPTURE.COMPLETED"},
    )

    assert fake_client.post.await_count == 2
    verification_call = fake_client.post.await_args_list[1]
    assert verification_call.args[0].endswith("/v1/notifications/verify-webhook-signature")
    assert verification_call.kwargs["json"]["webhook_id"] == "webhook-id"


@pytest.mark.asyncio
async def test_paypal_signature_rejected_when_provider_says_failure(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_ID", "client")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_SECRET", "secret")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_WEBHOOK_ID", "webhook-id")
    fake_client = _FakeAsyncClient("FAILURE")
    monkeypatch.setattr(webhooks.httpx, "AsyncClient", lambda **kwargs: fake_client)

    with pytest.raises(HTTPException) as exc:
        await webhooks._verify_paypal_signature(
            _request({
                "PayPal-Transmission-Id": "transmission-id",
                "PayPal-Transmission-Time": "2026-12-09T12:00:00Z",
                "PayPal-Transmission-Sig": "signature",
                "PayPal-Cert-Url": "https://api.paypal.com/cert",
                "PayPal-Auth-Algo": "SHA256withRSA",
            }),
            {"event_type": "PAYMENT.CAPTURE.COMPLETED"},
        )

    assert exc.value.status_code == 400


def test_mercadopago_signature_accepts_valid_hmac(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "MERCADOPAGO_WEBHOOK_SECRET", "test-secret")
    request = _request(_valid_headers(), "data.id=123456")

    webhooks._verify_mercadopago_signature(request, "123456")


def test_mercadopago_signature_rejects_missing_headers(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "MERCADOPAGO_WEBHOOK_SECRET", "test-secret")

    with pytest.raises(HTTPException) as exc:
        webhooks._verify_mercadopago_signature(_request({}), "123456")

    assert exc.value.status_code == 401


def test_mercadopago_signature_rejects_tampered_signature(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "MERCADOPAGO_WEBHOOK_SECRET", "test-secret")
    headers = _valid_headers()
    headers["x-signature"] = "ts=1700000000,v1=" + ("0" * 64)

    with pytest.raises(HTTPException) as exc:
        webhooks._verify_mercadopago_signature(_request(headers), "123456")

    assert exc.value.status_code == 401


def test_mercadopago_signature_rejects_missing_secret(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "MERCADOPAGO_WEBHOOK_SECRET", None)

    with pytest.raises(HTTPException) as exc:
        webhooks._verify_mercadopago_signature(_request(_valid_headers()), "123456")

    assert exc.value.status_code == 503


def test_mercadopago_signature_is_bound_to_request_id_and_data_id(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "MERCADOPAGO_WEBHOOK_SECRET", "test-secret")

    with pytest.raises(HTTPException) as exc:
        webhooks._verify_mercadopago_signature(
            _request(_valid_headers(), "data.id=654321"),
            "654321",
        )

    assert exc.value.status_code == 401



def test_webhook_event_is_persisted_and_duplicate_is_ignored():
    from app.api.v1.endpoints.webhooks import _claim_event
    from app.database.database import SessionLocal
    from app.models import PaymentProvider, WebhookEvent

    db = SessionLocal()
    try:
        assert _claim_event(db, PaymentProvider.STRIPE, "evt-idempotency-test", "checkout.session.completed")
        db.commit()
        assert not _claim_event(db, PaymentProvider.STRIPE, "evt-idempotency-test", "checkout.session.completed")
        assert db.query(WebhookEvent).filter(
            WebhookEvent.provider == "stripe",
            WebhookEvent.event_id == "evt-idempotency-test",
        ).count() == 1
    finally:
        db.close()


def test_payment_state_machine_rejects_regression():
    from app.api.v1.endpoints.webhooks import _transition
    from app.models import Payment, PaymentStatus

    payment = Payment(status=PaymentStatus.PENDING.value)
    assert _transition(payment, PaymentStatus.PAID)
    assert payment.status == PaymentStatus.PAID.value
    assert _transition(payment, PaymentStatus.REFUNDED)
    assert payment.status == PaymentStatus.REFUNDED.value
    assert not _transition(payment, PaymentStatus.PAID)
    assert payment.status == PaymentStatus.REFUNDED.value

    paid = Payment(status=PaymentStatus.PAID.value)
    assert _transition(paid, PaymentStatus.DISPUTED)
    assert paid.status == PaymentStatus.DISPUTED.value
    assert _transition(paid, PaymentStatus.CHARGEBACK)
    assert paid.status == PaymentStatus.CHARGEBACK.value
    assert not _transition(paid, PaymentStatus.PAID)

    partial = Payment(status=PaymentStatus.PAID.value)
    assert _transition(partial, PaymentStatus.PARTIALLY_REFUNDED)
    assert _transition(partial, PaymentStatus.REFUNDED)

    failed = Payment(status=PaymentStatus.FAILED.value)
    assert not _transition(failed, PaymentStatus.PAID)
    assert failed.status == PaymentStatus.FAILED.value
