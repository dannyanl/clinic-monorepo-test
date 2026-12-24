"""End-to-end tests for approved cross-network medical attachment copying."""
import io
from hashlib import sha256
from uuid import uuid4

from pypdf import PdfWriter

from app.core.security import decode_token, hash_password
from app.database.database import SessionLocal
from app.models import (
    Patient, PatientDocument, PatientRecordTransferRequest,
    PatientTransferredAttachment, Tenant, TenantNetworkAdmin, User,
)


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _synthetic_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_source_approved_attachment_is_copied_and_downloaded_only_in_destination(client, admin_token):
    suffix = uuid4().hex[:10]
    patient_email = f"attachment-transfer-patient-{suffix}@example.com"
    patient_password = "PatientPass!123"
    created = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": patient_email, "full_name": "Synthetic Attachment Patient",
        "password": patient_password,
    })
    assert created.status_code == 201, created.text

    binary = _synthetic_pdf()
    db = SessionLocal()
    try:
        owner = db.get(User, int(decode_token(admin_token)["sub"]))
        source = db.get(Tenant, owner.tenant_id)
        destination = Tenant(
            slug=f"attachment-destination-{suffix}",
            name="Synthetic Attachment Destination",
            plan="starter", status="active",
        )
        db.add(destination)
        db.flush()
        patient = db.query(Patient).join(User).filter(User.email == patient_email).one()
        document = PatientDocument(
            patient_id=patient.id, tenant_id=source.id,
            uploaded_by_user_id=owner.id, title="Synthetic referral attachment",
            description="Synthetic PDF used for transfer integration testing",
            file_path="database://synthetic-source-document",
            file_data=binary, storage_backend="database",
            file_name="synthetic-referral.pdf", file_size=len(binary),
            mime_type="application/pdf",
        )
        db.add(document)
        existing_grant = db.query(TenantNetworkAdmin).filter_by(
            user_id=owner.id, network_id=None, tenant_id=source.id
        ).first()
        if existing_grant:
            existing_grant.is_active = True
        else:
            db.add(TenantNetworkAdmin(
                user_id=owner.id, network_id=None, tenant_id=source.id, is_active=True,
            ))
        db.commit()
        destination_id = destination.id
        source_id = source.id
        document_id = document.id
        patient_id = patient.id
    finally:
        db.close()

    patient_login = client.post("/api/v1/auth/login", json={
        "email": patient_email, "password": patient_password,
    })
    assert patient_login.status_code == 200, patient_login.text
    patient_headers = _headers(patient_login.json()["access_token"])
    linked = client.post(
        f"/api/v1/patients/me/clinics/{destination_id}",
        headers=patient_headers,
        json={"current_password": patient_password},
    )
    assert linked.status_code == 201, linked.text

    submitted = client.post("/api/v1/patient-record-transfers/requests",
        headers=patient_headers, json={
            "destination_tenant_id": destination_id,
            "consent_confirmed": True,
            "idempotency_key": f"attachment-transfer-{suffix}",
        })
    assert submitted.status_code == 201, submitted.text
    request_id = submitted.json()["id"]

    candidates = client.get(
        f"/api/v1/patient-record-transfers/origin/{request_id}/available-records",
        headers=_headers(admin_token),
    )
    assert candidates.status_code == 200, candidates.text
    candidate = next(item for item in candidates.json()["items"]
                     if item["resource_type"] == "patient_document"
                     and item["record_id"] == str(document_id))
    assert candidate["preview"]["file_name"] == "synthetic-referral.pdf"
    assert candidate["preview"]["attachment_sha256"] == sha256(binary).hexdigest()
    assert "file_path" not in candidate["preview"]

    approved = client.post(
        f"/api/v1/patient-record-transfers/origin/{request_id}/decision",
        headers=_headers(admin_token),
        json={"decision": "approve", "selections": [{
            "resource_type": "patient_document",
            "record_id": str(document_id),
            "preview_checksum": candidate["preview_checksum"],
        }]},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["transferred_records"] == 1

    pending = client.get(
        "/api/v1/patient-record-transfers/origin/pending-attachments",
        headers=_headers(admin_token),
    )
    assert pending.status_code == 200, pending.text
    assert any(item["request_id"] == request_id and item["document_id"] == document_id
               for item in pending.json()["items"])

    # Same-size binary replacement after review must be rejected.
    db = SessionLocal()
    try:
        source_document = db.get(PatientDocument, document_id)
        source_document.file_data = b"X" * len(binary)
        db.commit()
    finally:
        db.close()
    changed = client.post(
        f"/api/v1/patient-record-transfers/origin/{request_id}/attachments/{document_id}/approve",
        headers=_headers(admin_token),
    )
    assert changed.status_code == 409, changed.text

    db = SessionLocal()
    try:
        source_document = db.get(PatientDocument, document_id)
        source_document.file_data = binary
        db.commit()
    finally:
        db.close()

    copied = client.post(
        f"/api/v1/patient-record-transfers/origin/{request_id}/attachments/{document_id}/approve",
        headers=_headers(admin_token),
    )
    assert copied.status_code == 201, copied.text
    assert copied.json()["status"] == "transferred"
    assert copied.json()["checksum_sha256"] == sha256(binary).hexdigest()
    assert "storage_path" not in copied.json()

    pending_after_copy = client.get(
        "/api/v1/patient-record-transfers/origin/pending-attachments",
        headers=_headers(admin_token),
    )
    assert pending_after_copy.status_code == 200, pending_after_copy.text
    assert not any(item["request_id"] == request_id and item["document_id"] == document_id
                   for item in pending_after_copy.json()["items"])

    retry = client.post(
        f"/api/v1/patient-record-transfers/origin/{request_id}/attachments/{document_id}/approve",
        headers=_headers(admin_token),
    )
    assert retry.status_code == 201, retry.text
    assert retry.json()["status"] == "already_transferred"

    activated = client.post(
        f"/api/v1/patients/me/clinics/{destination_id}/activate",
        headers=patient_headers,
    )
    assert activated.status_code == 200, activated.text
    destination_headers = _headers(activated.json()["access_token"])

    listed = client.get(
        "/api/v1/patient-record-transfers/destination/attachments",
        headers=destination_headers,
    )
    assert listed.status_code == 200, listed.text
    attachment = next(item for item in listed.json()["items"]
                      if item["transferred_record_id"] > 0)
    assert attachment["file_name"] == "synthetic-referral.pdf"
    assert attachment["checksum_sha256"] == sha256(binary).hexdigest()

    downloaded = client.get(
        f"/api/v1/patient-record-transfers/destination/attachments/{attachment['id']}/download",
        headers=destination_headers,
    )
    assert downloaded.status_code == 200, downloaded.text
    assert downloaded.content == binary
    assert downloaded.headers["cache-control"] == "no-store"

    db = SessionLocal()
    try:
        source_document = db.get(PatientDocument, document_id)
        assert source_document is not None
        assert source_document.file_data == binary
        assert db.query(PatientTransferredAttachment).filter_by(
            id=attachment["id"], patient_id=patient_id,
            source_tenant_id=source_id, destination_tenant_id=destination_id,
        ).one_or_none() is not None
        assert db.query(PatientRecordTransferRequest).filter_by(id=request_id).one().status == "transferred"
    finally:
        db.close()
