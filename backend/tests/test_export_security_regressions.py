"""End-to-end regression matrix for privacy exports and tenant boundaries.

These tests exercise the HTTP routes with persisted records and real auth tokens,
not only isolated permission helpers.
"""
import json
from uuid import uuid4

from app.core.security import create_access_token, hash_password
from app.database.database import SessionLocal
from app.models import (
    DataExportRequest,
    Patient,
    PHIAccessLog,
    PrivacyPolicy,
    Tenant,
    User,
)


def _suffix():
    return uuid4().hex


def _tenant(db, label):
    suffix = _suffix()
    row = Tenant(
        slug=f"{label}-{suffix[:16]}",
        name=f"{label} regression clinic",
        status="active",
    )
    db.add(row)
    db.flush()
    return row


def _user(db, tenant_id, role, label):
    suffix = _suffix()
    row = User(
        email=f"{label}-{suffix}@regression.test",
        full_name=f"{label} Regression User",
        hashed_password=hash_password("RegressionPass123!"),
        role=role,
        tenant_id=tenant_id,
        is_active=True,
    )
    db.add(row)
    db.flush()
    return row


def _headers(user):
    token = create_access_token(
        user.id, user.role, user.tenant_id,
        token_version=user.token_version,
    )
    return {"Authorization": f"Bearer {token}"}


def test_patient_data_export_is_self_only_audited_and_not_cacheable(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "self-export")
        patient_user = _user(db, tenant.id, "patient", "export-owner")
        other_user = _user(db, tenant.id, "patient", "export-other")
        own_patient = Patient(
            user_id=patient_user.id,
            tenant_id=tenant.id,
            notes="OWN-PRIVATE-CLINICAL-NOTE",
            allergies="OWN-PRIVATE-ALLERGY",
        )
        other_patient = Patient(
            user_id=other_user.id,
            tenant_id=tenant.id,
            notes="OTHER-PATIENT-SECRET-NOTE",
            allergies="OTHER-PATIENT-SECRET-ALLERGY",
        )
        db.add_all([own_patient, other_patient])
        db.commit()
        db.refresh(patient_user)
        own_patient_id = own_patient.id
        owner_headers = _headers(patient_user)
    finally:
        db.close()

    response = client.get(
        "/api/v1/compliance/me/data-export.json",
        headers=owner_headers,
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "attachment;" in response.headers["content-disposition"]

    payload = response.json()
    assert payload["patient"]["notes"] == "OWN-PRIVATE-CLINICAL-NOTE"
    assert payload["patient"]["allergies"] == "OWN-PRIVATE-ALLERGY"
    serialized = json.dumps(payload)
    assert "OTHER-PATIENT-SECRET-NOTE" not in serialized
    assert "OTHER-PATIENT-SECRET-ALLERGY" not in serialized

    db = SessionLocal()
    try:
        audit = db.query(PHIAccessLog).filter(
            PHIAccessLog.user_id == payload["user"]["id"],
            PHIAccessLog.patient_id == own_patient_id,
            PHIAccessLog.action == "export",
            PHIAccessLog.resource == "patient_data_export",
        ).first()
        assert audit is not None
        assert audit.tenant_id is not None
    finally:
        db.close()


def test_patient_csv_export_is_tenant_scoped_and_audited(client):
    db = SessionLocal()
    try:
        own_tenant = _tenant(db, "csv-own")
        foreign_tenant = _tenant(db, "csv-foreign")
        admin = _user(db, own_tenant.id, "admin", "csv-admin")
        own_user = _user(db, own_tenant.id, "patient", "csv-own-patient")
        foreign_user = _user(db, foreign_tenant.id, "patient", "csv-foreign-patient")
        own_patient = Patient(user_id=own_user.id, tenant_id=own_tenant.id, dni="OWN-DNI")
        foreign_patient = Patient(
            user_id=foreign_user.id,
            tenant_id=foreign_tenant.id,
            dni="FOREIGN-DNI-SECRET",
        )
        db.add_all([own_patient, foreign_patient])
        db.commit()
        own_patient_id = own_patient.id
        foreign_patient_id = foreign_patient.id
        admin_id = admin.id
        headers = _headers(admin)
    finally:
        db.close()

    response = client.get("/api/v1/export/patients.csv", headers=headers)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "csv-own-patient" in response.text
    assert "FOREIGN-DNI-SECRET" not in response.text
    assert "csv-foreign-patient" not in response.text

    db = SessionLocal()
    try:
        exported_ids = {
            row.patient_id
            for row in db.query(PHIAccessLog).filter(
                PHIAccessLog.user_id == admin_id,
                PHIAccessLog.resource == "patient_export",
                PHIAccessLog.action == "export",
            ).all()
        }
        assert own_patient_id in exported_ids
        assert foreign_patient_id not in exported_ids
    finally:
        db.close()


def test_policy_acceptance_and_data_request_resolution_cannot_cross_tenants(client):
    db = SessionLocal()
    try:
        own_tenant = _tenant(db, "policy-own")
        foreign_tenant = _tenant(db, "policy-foreign")
        admin = _user(db, own_tenant.id, "admin", "policy-admin")
        foreign_policy = PrivacyPolicy(
            tenant_id=foreign_tenant.id,
            kind="privacy",
            version=f"foreign-{_suffix()[:8]}",
            content="FOREIGN TENANT POLICY",
            active="true",
        )
        foreign_request = DataExportRequest(
            tenant_id=foreign_tenant.id,
            user_id=_user(db, foreign_tenant.id, "patient", "request-owner").id,
            kind="delete",
            status="pending",
        )
        db.add_all([foreign_policy, foreign_request])
        db.commit()
        policy_id = foreign_policy.id
        request_id = foreign_request.id
        headers = _headers(admin)
    finally:
        db.close()

    acceptance = client.post(
        "/api/v1/compliance/policies/accept",
        headers=headers,
        json={"policy_id": policy_id},
    )
    assert acceptance.status_code == 404

    listed = client.get("/api/v1/compliance/data-requests", headers=headers)
    assert listed.status_code == 200, listed.text
    assert request_id not in {row["id"] for row in listed.json()}

    resolved = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/resolve",
        headers=headers,
    )
    assert resolved.status_code == 404

    db = SessionLocal()
    try:
        still_pending = db.get(DataExportRequest, request_id)
        assert still_pending is not None
        assert still_pending.status == "pending"
    finally:
        db.close()


def test_patient_data_export_rejects_superadmin_and_unauthenticated_requests(client):
    from app.api.v1.dependencies.auth import get_current_active_user

    anonymous = client.get("/api/v1/compliance/me/data-export.json")
    assert anonymous.status_code == 401

    db = SessionLocal()
    try:
        superadmin = _user(db, None, "superadmin", "export-superadmin")
        db.commit()
        db.refresh(superadmin)
    finally:
        db.close()

    # Override only the authenticated principal: this test targets the
    # endpoint's explicit superadmin PHI prohibition, not JWT/tenant routing.
    client.app.dependency_overrides[get_current_active_user] = lambda: superadmin
    try:
        denied = client.get("/api/v1/compliance/me/data-export.json")
        assert denied.status_code == 403
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
