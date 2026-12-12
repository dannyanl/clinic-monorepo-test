from uuid import uuid4

import pytest

from app.core.security import hash_password
from app.database.database import SessionLocal
from app.models import ConsentSignature, PHIAccessLog, Patient, Tenant, User
from app.models.consent import consent_digest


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

    db = SessionLocal()
    try:
        signature = db.query(ConsentSignature).filter(
            ConsentSignature.id == signed.json()["id"]
        ).one()
        assert signature.snapshot_code == f"privacy-{suffix}"
        assert signature.snapshot_title == "Privacy consent"
        assert signature.snapshot_sha256 == consent_digest({
            "template_id": template_id,
            "code": f"privacy-{suffix}",
            "title": "Privacy consent",
            "version": 1,
            "body": "Version one terms",
        })
        assert signature.signature_sha256 == consent_digest({
            "patient_id": signature.patient_id,
            "template_id": signature.template_id,
            "template_version": signature.template_version,
            "signature_text": signature.signature_text,
            "snapshot_sha256": signature.snapshot_sha256,
            "signed_at": signature.signed_at.isoformat(),
        })
        signature.signature_text = "tampered"
        with pytest.raises(ValueError, match="immutable"):
            db.flush()
        db.rollback()

        signature = db.query(ConsentSignature).filter(
            ConsentSignature.id == signed.json()["id"]
        ).one()
        db.delete(signature)
        with pytest.raises(ValueError, match="immutable"):
            db.flush()
        db.rollback()
        assert db.query(ConsentSignature).filter(
            ConsentSignature.id == signed.json()["id"]
        ).one_or_none() is not None
    finally:
        db.close()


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



def test_consent_templates_are_scoped_to_their_clinic(client):
    suffix = uuid4().hex[:10]
    db = SessionLocal()
    try:
        tenant_a = Tenant(
            slug=f"consent-a-{suffix}", name="Consent Clinic A", status="active"
        )
        tenant_b = Tenant(
            slug=f"consent-b-{suffix}", name="Consent Clinic B", status="active"
        )
        db.add_all([tenant_a, tenant_b])
        db.flush()
        admin = User(
            email=f"consent-admin-{suffix}@example.com",
            full_name="Consent Clinic Admin",
            hashed_password=hash_password("SecurePass123!"),
            role="admin",
            tenant_id=tenant_a.id,
            is_active=True,
        )
        patient_user = User(
            email=f"consent-patient-{suffix}@example.com",
            full_name="Foreign Consent Patient",
            hashed_password=hash_password("SecurePass123!"),
            role="patient",
            tenant_id=tenant_b.id,
            is_active=True,
        )
        db.add_all([admin, patient_user])
        db.flush()
        patient = Patient(user_id=patient_user.id, tenant_id=tenant_b.id)
        db.add(patient)
        db.commit()
        admin_email = admin.email
        patient_email = patient_user.email
    finally:
        db.close()

    admin_login = client.post("/api/v1/auth/login", json={
        "email": admin_email, "password": "SecurePass123!",
    })
    assert admin_login.status_code == 200, admin_login.text
    admin_headers = _headers(admin_login.json()["access_token"])

    template = client.post("/api/v1/consents/templates", headers=admin_headers, json={
        "code": f"clinic-consent-{suffix}",
        "title": "Clinic A consent",
        "body": "Terms belonging to clinic A",
        "version": 1,
    })
    assert template.status_code == 201, template.text
    template_id = template.json()["id"]

    patient_login = client.post("/api/v1/auth/login", json={
        "email": patient_email, "password": "SecurePass123!",
    })
    assert patient_login.status_code == 200, patient_login.text
    patient_headers = _headers(patient_login.json()["access_token"])

    hidden = client.get(
        f"/api/v1/consents/templates/{template_id}", headers=patient_headers,
    )
    assert hidden.status_code == 404

    cross_tenant_sign = client.post(
        "/api/v1/consents/sign",
        headers=patient_headers,
        json={"template_id": template_id, "signature_text": "Not authorized"},
    )
    assert cross_tenant_sign.status_code == 404



def test_consent_signature_rolls_back_when_phi_audit_write_fails(client, admin_token, monkeypatch):
    suffix = uuid4().hex[:10]
    template = client.post(
        "/api/v1/consents/templates",
        headers=_headers(admin_token),
        json={
            "code": f"audit-rollback-{suffix}",
            "title": "Audit rollback consent",
            "body": "Terms requiring an audit event",
            "version": 1,
        },
    )
    assert template.status_code == 201, template.text

    patient = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"consent-audit-{suffix}@test.com",
        "full_name": "Consent Audit Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text
    login = client.post("/api/v1/auth/login", json={
        "email": f"consent-audit-{suffix}@test.com",
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text

    def fail_audit(*args, **kwargs):
        raise RuntimeError("simulated PHI audit failure")

    monkeypatch.setattr("app.api.v1.endpoints.consents.log_phi", fail_audit)
    with pytest.raises(RuntimeError, match="simulated PHI audit failure"):
        client.post(
            "/api/v1/consents/sign",
            headers=_headers(login.json()["access_token"]),
            json={
                "template_id": template.json()["id"],
                "signature_text": "Patient signed",
            },
        )

    db = SessionLocal()
    try:
        patient_row = db.query(Patient).join(User).filter(
            User.email == f"consent-audit-{suffix}@test.com"
        ).one()
        assert db.query(ConsentSignature).filter(
            ConsentSignature.patient_id == patient_row.id,
            ConsentSignature.template_id == template.json()["id"],
        ).count() == 0
    finally:
        db.close()
