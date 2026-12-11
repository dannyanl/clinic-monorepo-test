from uuid import uuid4

from app.database.database import SessionLocal
from app.models import PHIAccessLog


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_consent_signatures_preserve_version_and_reject_duplicate(client, admin_token):
    suffix = uuid4().hex[:10]
    template = client.post(
        "/api/v1/consents/templates",
        headers=_headers(admin_token),
        json={
            "code": f"privacy-{suffix}",
            "title": "Privacy consent",
            "body": "Version one terms",
            "version": 1,
        },
    )
    assert template.status_code == 201, template.text
    template_id = template.json()["id"]

    patient = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"consent-{suffix}@test.com",
        "full_name": "Consent Test Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text
    login = client.post("/api/v1/auth/login", json={
        "email": f"consent-{suffix}@test.com",
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    patient_headers = _headers(login.json()["access_token"])

    signed = client.post("/api/v1/consents/sign", headers=patient_headers, json={
        "template_id": template_id,
        "signature_text": "Patient signed",
    })
    assert signed.status_code == 201, signed.text
    assert signed.json()["template_version"] == 1

    audit_db = SessionLocal()
    try:
        audit_event = audit_db.query(PHIAccessLog).filter(
            PHIAccessLog.resource == "consent_signature",
            PHIAccessLog.resource_id == signed.json()["id"],
            PHIAccessLog.action == "edit",
        ).one_or_none()
        assert audit_event is not None
    finally:
        audit_db.close()

    duplicate = client.post("/api/v1/consents/sign", headers=patient_headers, json={
        "template_id": template_id,
        "signature_text": "Patient signed again",
    })
    assert duplicate.status_code == 409

    updated = client.put(
        f"/api/v1/consents/templates/{template_id}",
        headers=_headers(admin_token),
        json={
            "code": f"privacy-{suffix}",
            "title": "Privacy consent updated",
            "body": "Version two terms",
            "version": 2,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == 2

    signed_v2 = client.post("/api/v1/consents/sign", headers=patient_headers, json={
        "template_id": template_id,
        "signature_text": "Patient signed version two",
    })
    assert signed_v2.status_code == 201, signed_v2.text
    assert signed_v2.json()["template_version"] == 2

    stale_update = client.put(
        f"/api/v1/consents/templates/{template_id}",
        headers=_headers(admin_token),
        json={
            "code": f"privacy-{suffix}",
            "title": "Stale update",
            "body": "Stale terms",
            "version": 2,
        },
    )
    assert stale_update.status_code == 409

    history = client.get("/api/v1/consents/me", headers=patient_headers)
    assert history.status_code == 200, history.text
    assert [item["template_version"] for item in history.json()] == [2, 1]


def test_consent_signature_text_matches_database_limit(client, admin_token):
    suffix = uuid4().hex[:10]
    template = client.post(
        "/api/v1/consents/templates",
        headers=_headers(admin_token),
        json={
            "code": f"length-{suffix}",
            "title": "Length test",
            "body": "Terms",
        },
    )
    assert template.status_code == 201, template.text
    too_long = "x" * 256

    patient = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"consent-length-{suffix}@test.com",
        "full_name": "Consent Length Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text
    login = client.post("/api/v1/auth/login", json={
        "email": f"consent-length-{suffix}@test.com",
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text

    response = client.post(
        "/api/v1/consents/sign",
        headers=_headers(login.json()["access_token"]),
        json={"template_id": template.json()["id"], "signature_text": too_long},
    )
    assert response.status_code == 422
