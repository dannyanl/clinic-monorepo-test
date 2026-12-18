"""Acceptance tests for Phase 20 privacy rights and retention controls."""
import base64
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.core.security import create_access_token, hash_password
from app.database.database import SessionLocal
from app.models import (
    DataExportRequest,
    DataRetentionPolicy,
    ConsentSignature,
    ConsentTemplate,
    Patient,
    PatientDocument,
    PHIAccessLog,
    RefreshToken,
    Tenant,
    User,
)


def _tenant(db, label):
    suffix = uuid4().hex[:12]
    row = Tenant(slug=f"{label}-{suffix}", name=f"{label} clinic", status="active")
    db.add(row)
    db.flush()
    return row


def _user(db, tenant_id, role, label):
    suffix = uuid4().hex
    row = User(
        email=f"{label}-{suffix}@phase20.test",
        full_name=f"{label} User",
        hashed_password=hash_password("Phase20TestPass123!"),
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


def test_rectification_request_requires_review_and_updates_only_allowlisted_fields(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "rectify")
        patient_user = _user(db, tenant.id, "patient", "rectify-patient")
        admin = _user(db, tenant.id, "admin", "rectify-admin")
        patient = Patient(user_id=patient_user.id, tenant_id=tenant.id, notes="CLINICAL-NOTE-UNCHANGED")
        db.add(patient)
        db.commit()
        patient_id = patient.id
        patient_user_id = patient_user.id
        patient_headers = _headers(patient_user)
        admin_headers = _headers(admin)
    finally:
        db.close()

    created = client.post(
        "/api/v1/compliance/data-requests",
        headers=patient_headers,
        json={
            "kind": "rectification",
            "requested_changes": {
                "full_name": "Corrected Patient",
                "phone": "+15551234567",
                "dni": "UPDATED-ID",
                "birth_date": "1990-04-12",
            },
        },
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]

    mine = client.get("/api/v1/compliance/me/data-requests", headers=patient_headers)
    assert mine.status_code == 200
    assert mine.json()[0]["id"] == request_id
    assert mine.json()[0]["status"] == "pending"

    reviewed = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/review",
        headers=admin_headers,
        json={"status": "approved", "decision_notes": "Identity verified by clinic."},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "completed"

    db = SessionLocal()
    try:
        patient_user = db.get(User, patient_user_id)
        patient = db.get(Patient, patient_id)
        assert patient_user.full_name == "Corrected Patient"
        assert patient_user.phone == "+15551234567"
        assert patient.dni == "UPDATED-ID"
        assert str(patient.birth_date) == "1990-04-12"
        assert patient.notes == "CLINICAL-NOTE-UNCHANGED"
        assert db.query(PHIAccessLog).filter(
            PHIAccessLog.patient_id == patient_id,
            PHIAccessLog.resource == "privacy_request_review",
        ).count() == 1
    finally:
        db.close()


def test_rectification_rejects_clinical_note_mutation(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "rectify-deny")
        patient_user = _user(db, tenant.id, "patient", "rectify-deny-patient")
        db.add(Patient(user_id=patient_user.id, tenant_id=tenant.id))
        db.commit()
        headers = _headers(patient_user)
    finally:
        db.close()

    response = client.post(
        "/api/v1/compliance/data-requests",
        headers=headers,
        json={"kind": "rectification", "requested_changes": {"notes": "rewrite diagnosis"}},
    )
    assert response.status_code == 422


def test_deletion_request_revokes_access_but_preserves_clinical_and_audit_records(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "delete")
        patient_user = _user(db, tenant.id, "patient", "delete-patient")
        admin = _user(db, tenant.id, "admin", "delete-admin")
        patient = Patient(user_id=patient_user.id, tenant_id=tenant.id, notes="RETAINED-CLINICAL-RECORD")
        db.add(patient)
        db.flush()
        document = PatientDocument(
            patient_id=patient.id, tenant_id=tenant.id,
            title="Retained synthetic clinical document",
            file_path="database://patient-documents",
            file_data=b"retained-document-content",
            storage_backend="database",
            file_name="retained.pdf", file_size=25, mime_type="application/pdf",
        )
        template = ConsentTemplate(
            code=f"RET-{uuid4().hex[:20]}",
            title="Retention consent", body="Signed synthetic consent text.",
            version=1, active="active",
        )
        db.add_all([document, template])
        db.flush()
        signature = ConsentSignature(
            template_id=template.id, patient_id=patient.id,
            template_version=1, signature_text="Synthetic patient signature",
            snapshot=template.body, snapshot_code=template.code,
            snapshot_title=template.title,
            snapshot_sha256="a" * 64, signature_sha256="b" * 64,
        )
        db.add(signature)
        db.flush()
        document_id, signature_id = document.id, signature.id
        token = RefreshToken(
            user_id=patient_user.id,
            jti=uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            revoked=False,
        )
        db.add(token)
        db.commit()
        patient_id = patient.id
        user_id = patient_user.id
        patient_headers = _headers(patient_user)
        admin_headers = _headers(admin)
    finally:
        db.close()

    created = client.post(
        "/api/v1/compliance/data-requests",
        headers=patient_headers,
        json={"kind": "delete", "notes": "Please close my patient account."},
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]

    reviewed = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/review",
        headers=admin_headers,
        json={"status": "approved"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "retained"

    db = SessionLocal()
    try:
        subject = db.get(User, user_id)
        patient = db.get(Patient, patient_id)
        request_row = db.get(DataExportRequest, request_id)
        token = db.query(RefreshToken).filter(RefreshToken.user_id == user_id).one()
        assert subject.is_active is False and subject.deleted_at is not None
        assert patient.deleted_at is not None
        assert patient.notes == "RETAINED-CLINICAL-RECORD"
        assert db.get(PatientDocument, document_id).file_data == b"retained-document-content"
        retained_signature = db.get(ConsentSignature, signature_id)
        assert retained_signature.signature_sha256 == "b" * 64
        assert token.revoked is True
        assert request_row.status == "retained"
        assert "remain retained" in request_row.decision_notes
        assert db.query(PHIAccessLog).filter(
            PHIAccessLog.patient_id == patient_id,
            PHIAccessLog.resource == "privacy_request_review",
        ).count() == 1
    finally:
        db.close()


def test_self_export_includes_database_document_content_and_is_audited(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "export-files")
        patient_user = _user(db, tenant.id, "patient", "export-files-patient")
        patient = Patient(user_id=patient_user.id, tenant_id=tenant.id)
        db.add(patient)
        db.flush()
        document = PatientDocument(
            patient_id=patient.id,
            tenant_id=tenant.id,
            title="Synthetic lab result",
            file_path="database://patient-documents",
            file_data=b"synthetic-pdf-content",
            storage_backend="database",
            file_name="lab-result.pdf",
            file_size=21,
            mime_type="application/pdf",
        )
        db.add(document)
        db.commit()
        patient_id = patient.id
        headers = _headers(patient_user)
    finally:
        db.close()

    response = client.get("/api/v1/compliance/me/data-export.json", headers=headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    exported = payload["patient_documents"][0]
    assert exported["title"] == "Synthetic lab result"
    assert exported["binary_content_included"] is True
    assert base64.b64decode(exported["content_base64"]) == b"synthetic-pdf-content"
    assert response.headers["cache-control"] == "no-store"

    db = SessionLocal()
    try:
        assert db.query(PHIAccessLog).filter(
            PHIAccessLog.patient_id == patient_id,
            PHIAccessLog.action == "export",
            PHIAccessLog.resource == "patient_data_export",
        ).count() == 1
    finally:
        db.close()


def test_retention_policy_is_tenant_scoped_review_only_and_never_deletes(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "retention")
        other_tenant = _tenant(db, "retention-other")
        admin = _user(db, tenant.id, "admin", "retention-admin")
        other_admin = _user(db, other_tenant.id, "admin", "retention-other-admin")
        patient_user = _user(db, tenant.id, "patient", "retention-patient")
        patient = Patient(user_id=patient_user.id, tenant_id=tenant.id)
        db.add(patient)
        db.flush()
        old_document = PatientDocument(
            patient_id=patient.id,
            tenant_id=tenant.id,
            title="Old synthetic document",
            file_path="database://patient-documents",
            file_data=b"retention-test",
            storage_backend="database",
            file_name="old.pdf",
            file_size=14,
            mime_type="application/pdf",
            created_at=datetime.utcnow() - timedelta(days=500),
        )
        db.add(old_document)
        db.commit()
        document_id = old_document.id
        retention_tenant_id = tenant.id
        admin_headers = _headers(admin)
        other_headers = _headers(other_admin)
    finally:
        db.close()

    saved = client.put(
        "/api/v1/compliance/retention-policies/patient_documents",
        headers=admin_headers,
        json={
            "retention_days": 365,
            "enabled": True,
            "legal_hold": True,
            "notes": "Review required; synthetic test policy.",
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["enforcement_mode"] == "manual_review_only"

    preview = client.post(
        "/api/v1/compliance/retention-policies/patient_documents/preview",
        headers=admin_headers,
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["candidate_count"] == 1
    assert preview.json()["legal_hold"] is True
    assert preview.json()["blocked_by_legal_hold"] is True
    assert preview.json()["deletion_performed"] is False

    foreign = client.get("/api/v1/compliance/retention-policies", headers=other_headers)
    assert foreign.status_code == 200
    assert foreign.json() == []

    db = SessionLocal()
    try:
        assert db.get(PatientDocument, document_id) is not None
        policy = db.query(DataRetentionPolicy).filter(
            DataRetentionPolicy.tenant_id == retention_tenant_id,
            DataRetentionPolicy.category == "patient_documents",
        ).one()
        assert policy.legal_hold is True
    finally:
        db.close()


def test_export_request_requires_approval_and_completes_on_download(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "export-approval")
        patient_user = _user(db, tenant.id, "patient", "export-approval-patient")
        admin = _user(db, tenant.id, "admin", "export-approval-admin")
        db.add(Patient(user_id=patient_user.id, tenant_id=tenant.id))
        db.commit()
        patient_headers = _headers(patient_user)
        admin_headers = _headers(admin)
    finally:
        db.close()

    created = client.post(
        "/api/v1/compliance/data-requests",
        headers=patient_headers,
        json={"kind": "export"},
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]

    approved = client.post(
        f"/api/v1/compliance/data-requests/{request_id}/review",
        headers=admin_headers,
        json={"status": "approved", "decision_notes": "Verified request owner."},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    downloaded = client.get(
        f"/api/v1/compliance/me/data-export.json?request_id={request_id}",
        headers=patient_headers,
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.json()["export_version"] == "2.0"

    db = SessionLocal()
    try:
        row = db.get(DataExportRequest, request_id)
        assert row.status == "completed"
        assert row.resolved_at is not None
    finally:
        db.close()


def test_request_owner_cannot_review_their_own_privacy_request(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "self-review")
        admin = _user(db, tenant.id, "admin", "self-review-admin")
        db.commit()
        headers = _headers(admin)
    finally:
        db.close()

    created = client.post(
        "/api/v1/compliance/data-requests",
        headers=headers,
        json={"kind": "export"},
    )
    assert created.status_code == 201, created.text
    reviewed = client.post(
        f"/api/v1/compliance/data-requests/{created.json()['id']}/review",
        headers=headers,
        json={"status": "approved"},
    )
    assert reviewed.status_code == 403


def test_reading_phi_audit_stream_is_itself_audited(client):
    db = SessionLocal()
    try:
        tenant = _tenant(db, "audit-read")
        admin = _user(db, tenant.id, "admin", "audit-read-admin")
        db.commit()
        headers = _headers(admin)
        tenant_id = tenant.id
        user_id = admin.id
    finally:
        db.close()

    response = client.get("/api/v1/compliance/phi-access-logs", headers=headers)
    assert response.status_code == 200, response.text

    db = SessionLocal()
    try:
        event = db.query(PHIAccessLog).filter(
            PHIAccessLog.user_id == user_id,
            PHIAccessLog.tenant_id == tenant_id,
            PHIAccessLog.patient_id.is_(None),
            PHIAccessLog.action == "read",
            PHIAccessLog.resource == "phi_access_logs",
        ).one()
        assert event.patient_id is None
    finally:
        db.close()
