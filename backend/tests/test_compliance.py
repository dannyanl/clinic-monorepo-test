def test_active_policies(client, admin_token):
    r = client.get("/api/v1/compliance/policies/active",
                   headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200
    kinds = {p["kind"] for p in r.json()}
    assert "privacy" in kinds and "terms" in kinds


def test_data_export_self(client, admin_token):
    import os
    r = client.get("/api/v1/compliance/me/data-export.json",
                   headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == os.environ["FIRST_ADMIN_EMAIL"]


def test_phi_logs_admin_only(client, admin_token):
    r = client.get("/api/v1/compliance/phi-access-logs",
                   headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200



def test_privacy_request_rejects_unsupported_rectification_fields(client, admin_token):
    response = client.post(
        "/api/v1/compliance/data-requests",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"kind": "rectification", "requested_changes": {"diagnosis": "changed"}},
    )
    assert response.status_code == 422


def test_privacy_request_rejects_empty_rectification(client, admin_token):
    response = client.post(
        "/api/v1/compliance/data-requests",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"kind": "rectification", "requested_changes": {}},
    )
    assert response.status_code == 422


def test_retention_preview_is_review_only_and_honors_legal_hold(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    saved = client.put(
        "/api/v1/compliance/retention-policies/medical_records",
        headers=headers,
        json={
            "retention_days": 3650,
            "enabled": True,
            "legal_hold": True,
            "notes": "Synthetic test policy",
        },
    )
    assert saved.status_code == 200, saved.text
    preview = client.post(
        "/api/v1/compliance/retention-policies/medical_records/preview",
        headers=headers,
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["blocked_by_legal_hold"] is True
    assert body["deletion_performed"] is False
    assert body["enforcement_mode"] == "manual_review_only"


def test_data_export_does_not_expose_authentication_secrets(client, admin_token):
    response = client.get(
        "/api/v1/compliance/me/data-export.json",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "hashed_password" not in payload["user"]
    assert "token_version" not in payload["user"]
    assert response.headers["cache-control"] == "no-store"
