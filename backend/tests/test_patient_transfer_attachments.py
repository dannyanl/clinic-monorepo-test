"""Security and validation tests for cross-network medical attachment copies."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.patient_transfer_attachments import _read_document, _safe_name


def test_attachment_filename_strips_posix_and_windows_paths():
    assert _safe_name("../../private/report.pdf") == "report.pdf"
    assert _safe_name(r"C:\\private\\report.pdf") == "report.pdf"
    assert _safe_name("../") == "medical-document"


def test_attachment_copy_rejects_empty_source_bytes():
    document = SimpleNamespace(
        file_data=b"", file_path="unused", file_size=0,
        mime_type="application/pdf", file_name="empty.pdf",
    )
    with pytest.raises(HTTPException) as exc:
        _read_document(document)
    assert exc.value.status_code == 422


def test_attachment_copy_rejects_unapproved_mime_types():
    document = SimpleNamespace(
        file_data=b"not-a-medical-file", file_path="unused", file_size=18,
        mime_type="application/x-executable", file_name="payload.bin",
    )
    with pytest.raises(HTTPException) as exc:
        _read_document(document)
    assert exc.value.status_code == 415


def test_destination_attachment_listing_is_available_to_clinic_admin(client, admin_token):
    response = client.get(
        "/api/v1/patient-record-transfers/destination/attachments",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["items"] == []
    assert response.json()["offset"] == 0


def test_destination_attachment_listing_rejects_roles_without_patient_scope(client, receptionist_token):
    response = client.get(
        "/api/v1/patient-record-transfers/destination/attachments",
        headers={"Authorization": f"Bearer {receptionist_token}"},
    )
    assert response.status_code == 403, response.text


from datetime import datetime, timedelta, timezone

from app.api.v1.endpoints.patient_transfer_attachments import _ensure_transfer_not_expired


def test_expired_patient_transfer_cannot_copy_attachment():
    transfer = SimpleNamespace(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    with pytest.raises(HTTPException) as exc:
        _ensure_transfer_not_expired(transfer)
    assert exc.value.status_code == 410


def test_naive_expired_patient_transfer_cannot_copy_attachment():
    transfer = SimpleNamespace(expires_at=datetime.utcnow() - timedelta(seconds=1))
    with pytest.raises(HTTPException) as exc:
        _ensure_transfer_not_expired(transfer)
    assert exc.value.status_code == 410
