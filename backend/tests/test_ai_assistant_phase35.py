from app.config.settings import settings


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_ai_assistant_status_is_disabled_by_default(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)
    response = client.get("/api/v1/ai-assistant/status", headers=_headers(admin_token))
    assert response.status_code == 200, response.text
    assert response.json()["enabled"] is False
    assert response.json()["human_review_required"] is True
    assert response.json()["persists_prompts_or_outputs"] is False


def test_ai_assistant_refuses_generation_when_disabled(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", False)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "administrative_summary",
        "source_text": "Synthetic clinic operations summary with enough text.",
    })
    assert response.status_code == 503
    assert "disabled" in response.json()["detail"].lower()


def test_ai_assistant_blocks_clinical_phi_without_explicit_approval(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_ALLOW_PHI", False)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "clinical_summary", "encounter_id": 987654,
        "source_text": "Synthetic clinical notes that must not be transmitted.",
    })
    assert response.status_code == 403
    assert "phi processing" in response.json()["detail"].lower()


def test_ai_assistant_requires_provider_configuration(client, admin_token, monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_API_BASE_URL", None)
    monkeypatch.setattr(settings, "AI_API_KEY", None)
    monkeypatch.setattr(settings, "AI_MODEL", None)
    response = client.post("/api/v1/ai-assistant/draft", headers=_headers(admin_token), json={
        "task": "administrative_summary",
        "source_text": "Synthetic clinic operations summary with enough text.",
    })
    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()


def test_ai_assistant_requires_authentication(client):
    response = client.get("/api/v1/ai-assistant/status")
    assert response.status_code == 401
