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



def test_privacy_request_review_lifecycle_is_scoped_and_serialized(client, admin_token):
    import os
    from conftest import TestingSession
    from app.core.security import hash_password
    from app.models import User

    db = TestingSession()
    try:
        owner = db.query(User).filter(User.email == os.environ["FIRST_ADMIN_EMAIL"]).one()
        reviewer_email = "privacy-reviewer-test@clinic.app"
        reviewer = User(
            email=reviewer_email,
            full_name="Privacy Reviewer",
            hashed_password=hash_password("Reviewer!12345"),
            role="admin",
            tenant_id=owner.tenant_id,
            is_active=True,
            email_verified=True,
        )
        db.add(reviewer)
        db.commit()
    finally:
        db.close()

    created = client.post(
        "/api/v1/compliance/data-requests",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"kind": "export", "notes": "Synthetic lifecycle test"},
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    owner_claim = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/start-review",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert owner_claim.status_code == 403

    login = client.post(
        "/api/v1/auth/login",
        json={"email": reviewer_email, "password": "Reviewer!12345"},
    )
    assert login.status_code == 200, login.text
    reviewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    claimed = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/start-review",
        headers=reviewer_headers,
    )
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["status"] == "in_review"

    approved = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/review",
        headers=reviewer_headers,
        json={"status": "approved", "decision_notes": "Identity checked; synthetic test."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    delivered = client.get(
        "/api/v1/compliance/me/data-export.json",
        params={"request_id": request_id},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert delivered.status_code == 200, delivered.text
    delivered_request = next(item for item in delivered.json()["privacy_requests"] if item["id"] == request_id)
    assert delivered_request["status"] == "completed"

    duplicate_claim = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/start-review",
        headers=reviewer_headers,
    )
    assert duplicate_claim.status_code == 409
