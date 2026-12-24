"""API-level authorization and membership checks for cross-network transfers."""
from uuid import uuid4

from app.core.security import decode_token
from app.database.database import SessionLocal
from app.models import Tenant, User


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_patient_must_join_destination_clinic_before_requesting_transfer(client, admin_token):
    suffix = uuid4().hex[:10]
    destination_slug = f"transfer-destination-{suffix}"
    destination_email = f"transfer-destination-admin-{suffix}@example.com"

    db = SessionLocal()
    try:
        destination = Tenant(
            slug=destination_slug, name="Transfer Destination",
            plan="starter", status="active",
        )
        db.add(destination)
        db.flush()
        destination_admin = User(
            email=destination_email, full_name="Destination Admin",
            hashed_password="unused", role="admin", tenant_id=destination.id,
            is_active=True, email_verified=True,
        )
        db.add(destination_admin)
        db.commit()
        destination_id = destination.id
    finally:
        db.close()

    patient_email = f"transfer-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email, "full_name": "Transfer Test Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text
    patient_login = client.post("/api/v1/auth/login", json={
        "email": patient_email, "password": "PatientPass!123",
    })
    assert patient_login.status_code == 200, patient_login.text
    patient_token = patient_login.json()["access_token"]

    payload = {
        "destination_tenant_id": destination_id,
        "consent_confirmed": True,
        "idempotency_key": f"transfer-{suffix}-key",
    }
    denied = client.post("/api/v1/patient-record-transfers/requests",
                         headers=_auth(patient_token), json=payload)
    assert denied.status_code == 403, denied.text

    linked = client.post(
        f"/api/v1/patients/me/clinics/{destination_id}",
        headers=_auth(patient_token),
        json={"current_password": "PatientPass!123"},
    )
    assert linked.status_code == 201, linked.text

    accepted = client.post("/api/v1/patient-record-transfers/requests",
                           headers=_auth(patient_token), json=payload)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["status"] == "submitted"


def test_patient_cannot_open_source_administration_inbox(client, admin_token):
    suffix = uuid4().hex[:10]
    email = f"transfer-inbox-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": email, "full_name": "Inbox Isolation Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "PatientPass!123",
    })
    assert login.status_code == 200, login.text
    response = client.get("/api/v1/patient-record-transfers/origin/inbox",
                          headers=_auth(login.json()["access_token"]))
    assert response.status_code == 403, response.text
