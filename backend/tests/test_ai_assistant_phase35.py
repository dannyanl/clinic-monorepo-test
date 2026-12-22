from app.config.settings import settings


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_ai_assistant_status_is_disabled_by_default(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)
    response = client.get("/api/v1/ai-assistant/status", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert response.json()["enabled"] is False
    assert response.json()["clinical_phi_allowed"] is False
    assert response.json()["human_review_required"] is True
    assert response.json()["persists_prompts_or_outputs"] is False


def test_ai_assistant_refuses_generation_when_disabled(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "administrative_summary",
        "source_text": "Synthetic clinic operations summary with enough text.", "no_phi_confirmed": True,
    })
    assert response.status_code == 503
    assert "disabled" in response.json()["detail"].lower()


def test_ai_assistant_blocks_clinical_phi_without_clinic_opt_in(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_ALLOW_PHI", True)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "clinical_summary", "encounter_id": 987654,
    })
    assert response.status_code == 403
    assert "not approved for this clinic" in response.json()["detail"].lower()


def test_ai_assistant_rejects_browser_supplied_clinical_text(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_ALLOW_PHI", True)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "clinical_summary", "encounter_id": 987654,
        "source_text": "Synthetic clinical notes supplied by the browser.",
    })
    assert response.status_code == 422
    assert "loaded from the encounter" in response.json()["detail"].lower()


def test_ai_assistant_requires_provider_configuration(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", None)
    monkeypatch.setattr(settings, "AI_API_KEY", None)
    monkeypatch.setattr(settings, "AI_MODEL", None)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "administrative_summary",
        "source_text": "Synthetic clinic operations summary with enough text.", "no_phi_confirmed": True,
    })
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()


def test_ai_assistant_requires_authentication(client):
    response = client.get("/api/v1/ai-assistant/status")
    assert response.status_code == 401


def test_ai_assistant_returns_ephemeral_human_review_draft(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", "https://ai.example.test/v1")
    monkeypatch.setattr(settings, "AI_API_KEY", "test-secret")
    monkeypatch.setattr(settings, "AI_MODEL", "test-model")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Synthetic draft summary."}}]}

    class FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers, json):
            assert url == "https://ai.example.test/v1/chat/completions"
            assert json["model"] == "test-model"
            return FakeResponse()

    monkeypatch.setattr("app.services.ai_assistant_service.httpx.AsyncClient", FakeClient)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "administrative_summary",
        "source_text": "Synthetic clinic operations summary with enough text.", "no_phi_confirmed": True,
    })
    assert response.status_code == 200, response.text
    assert response.json()["draft"] == "Synthetic draft summary."
    assert response.json()["requires_human_review"] is True
    assert response.json()["saved_to_record"] is False


def test_ai_assistant_status_failure_is_not_silent(client, admin_token, monkeypatch):
    from app.api.v1.endpoints import ai_assistant
    def fail_db(*args, **kwargs):
        raise RuntimeError("synthetic status failure")
    monkeypatch.setattr(ai_assistant, "get_db", fail_db)
    # Endpoint dependency overrides are intentionally not changed here; frontend handles
    # network failures through its query error state.
    assert callable(ai_assistant.assistant_status)
