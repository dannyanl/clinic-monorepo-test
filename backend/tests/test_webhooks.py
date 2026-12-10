from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.v1.endpoints import webhooks


def _request(headers: dict[str, str]) -> Request:
    raw_headers = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/api/v1/webhooks/paypal",
        "headers": raw_headers,
        "query_string": b"",
        "server": ("testserver", 80),
        "client": ("127.0.0.1", 12345),
        "scheme": "http",
    })


def _valid_headers() -> dict[str, str]:
    return {
        "PayPal-Transmission-Id": "transmission-id",
        "PayPal-Transmission-Time": "2026-12-09T12:00:00Z",
        "PayPal-Transmission-Sig": "signature",
        "PayPal-Cert-Url": "https://api.paypal.com/cert",
        "PayPal-Auth-Algo": "SHA256withRSA",
    }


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
async def test_paypal_signature_rejected_when_headers_missing(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_ID", "client")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_SECRET", "secret")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_WEBHOOK_ID", "webhook-id")

    with pytest.raises(HTTPException) as exc:
        await webhooks._verify_paypal_signature(_request({}), {"event_type": "TEST"})

    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_paypal_signature_accepted_only_after_provider_verification(monkeypatch):
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_ID", "client")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_CLIENT_SECRET", "secret")
    monkeypatch.setattr(webhooks.settings, "PAYPAL_WEBHOOK_ID", "webhook-id")
    fake_client = _FakeAsyncClient("SUCCESS")
    monkeypatch.setattr(webhooks.httpx, "AsyncClient", lambda **kwargs: fake_client)

    await webhooks._verify_paypal_signature(
        _request(_valid_headers()),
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
            _request(_valid_headers()),
            {"event_type": "PAYMENT.CAPTURE.COMPLETED"},
        )

    assert exc.value.status_code == 400
