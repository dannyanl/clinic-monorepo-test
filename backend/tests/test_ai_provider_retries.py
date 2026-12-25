import httpx

from app.config.settings import settings


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _provider_response(status_code, payload=None, headers=None):
    request = httpx.Request("POST", "https://ai.example.test/v1/chat/completions")
    return httpx.Response(
        status_code,
        json=payload or {},
        headers=headers,
        request=request,
    )


def _configure_provider(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://ai.example.test/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "synthetic-test-key")
    monkeypatch.setattr(settings, "AI_MODEL", "synthetic-test-model")


def test_ai_provider_retries_503_then_returns_draft(client, admin_token, monkeypatch):
    _configure_provider(monkeypatch)
    responses = [
        _provider_response(503, {"error": {"message": "temporary overload"}}),
        _provider_response(200, {"choices": [{"message": {"content": "Synthetic recovered draft."}}]}),
    ]
    calls = []
    delays = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, *args, **kwargs):
            calls.append(1)
            return responses.pop(0)

    async def no_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr("app.services.ai_assistant_service.httpx.AsyncClient", FakeClient)
    monkeypatch.setattr("app.services.ai_assistant_service.asyncio.sleep", no_sleep)
    response = client.post(
        "/api/v1/ai-assistant/draft",
        headers=_headers(admin_token),
        json={
            "task": "administrative_summary",
            "source_text": "Synthetic clinic operations summary with enough text.",
            "no_phi_confirmed": True,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["draft"] == "Synthetic recovered draft."
    assert len(calls) == 2
    assert delays == [1.0]


def test_ai_provider_stops_after_three_transient_failures(client, admin_token, monkeypatch):
    _configure_provider(monkeypatch)
    calls = []
    delays = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, *args, **kwargs):
            calls.append(1)
            return _provider_response(503, {"error": {"message": "synthetic overload"}})

    async def no_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr("app.services.ai_assistant_service.httpx.AsyncClient", FakeClient)
    monkeypatch.setattr("app.services.ai_assistant_service.asyncio.sleep", no_sleep)
    response = client.post(
        "/api/v1/ai-assistant/draft",
        headers=_headers(admin_token),
        json={
            "task": "administrative_summary",
            "source_text": "Synthetic clinic operations summary with enough text.",
            "no_phi_confirmed": True,
        },
    )

    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"].lower()
    assert len(calls) == 3
    assert delays == [1.0, 2.0]


def test_ai_provider_does_not_retry_non_transient_404(client, admin_token, monkeypatch):
    _configure_provider(monkeypatch)
    calls = []

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, *args, **kwargs):
            calls.append(1)
            return _provider_response(404, {"error": {"message": "synthetic not found"}})

    monkeypatch.setattr("app.services.ai_assistant_service.httpx.AsyncClient", FakeClient)
    response = client.post(
        "/api/v1/ai-assistant/draft",
        headers=_headers(admin_token),
        json={
            "task": "administrative_summary",
            "source_text": "Synthetic clinic operations summary with enough text.",
            "no_phi_confirmed": True,
        },
    )

    assert response.status_code == 502
    assert len(calls) == 1
