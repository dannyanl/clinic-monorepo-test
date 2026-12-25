"""Tenant-isolation tests for patient document deletion."""
import uuid
from pathlib import Path

import pytest
import io


def _valid_pdf_bytes():
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


from app.api.v1.dependencies.auth import get_current_active_user
from app.database.database import SessionLocal
from app.models import Doctor, MedicalRecord, Patient, PatientDocument, Specialty, Tenant, User
from app.api.v1.endpoints.patient_documents import _safe_upload_name


def _seed_document(db, tmp_path, tenant_id):
    patient_user = User(
        email=f"patient-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Test patient",
        role="patient",
        tenant_id=tenant_id,
    )
    db.add(patient_user)
    db.flush()
    patient = Patient(user_id=patient_user.id, tenant_id=tenant_id)
    db.add(patient)
    db.flush()
    path = tmp_path / f"{uuid.uuid4().hex}.pdf"
    path.write_bytes(b"test")
    doc = PatientDocument(
        patient_id=patient.id,
        tenant_id=tenant_id,
        uploaded_by_user_id=patient_user.id,
        title="Test document",
        file_path=str(path),
        storage_backend="filesystem",
        file_name="test.pdf",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc, path


def _tenant(db):
    tenant = Tenant(
        slug=f"clinic-{uuid.uuid4().hex[:12]}",
        name="Test clinic",
        status="active",
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def test_admin_cannot_delete_document_from_another_tenant(client, tmp_path):
    db = SessionLocal()
    tenant_a = _tenant(db)
    tenant_b = _tenant(db)
    admin = User(
        email=f"admin-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant_a.id,
    )
    db.add(admin)
    db.commit()
    doc, path = _seed_document(db, tmp_path, tenant_b.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.delete(f"/api/v1/patient-documents/{doc.id}")
        assert response.status_code == 403
        assert db.get(PatientDocument, doc.id) is not None
        assert path.exists()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_unassigned_admin_cannot_delete_patient_document(client, tmp_path):
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"unassigned-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Unassigned admin",
        role="admin",
        tenant_id=None,
    )
    db.add(admin)
    db.commit()
    doc, path = _seed_document(db, tmp_path, tenant.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.delete(f"/api/v1/patient-documents/{doc.id}")
        assert response.status_code == 403
        assert db.get(PatientDocument, doc.id) is not None
        assert path.exists()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_superadmin_cannot_delete_patient_document(client, tmp_path):
    db = SessionLocal()
    tenant = _tenant(db)
    superadmin = User(
        email=f"superadmin-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Platform admin",
        role="superadmin",
        tenant_id=None,
    )
    db.add(superadmin)
    db.commit()
    doc, path = _seed_document(db, tmp_path, tenant.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: superadmin
    try:
        response = client.delete(f"/api/v1/patient-documents/{doc.id}")
        assert response.status_code == 403
        assert db.get(PatientDocument, doc.id) is not None
        assert path.exists()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_admin_can_delete_document_in_own_tenant(client, tmp_path, monkeypatch):
    from app.config.settings import settings
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"owner-admin-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    doc, path = _seed_document(db, tmp_path, tenant.id)
    doc_id = doc.id
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.delete(f"/api/v1/patient-documents/{doc_id}")
        assert response.status_code == 204
        db.expire_all()  # The API request deletes through a separate SQLAlchemy session.
        assert db.get(PatientDocument, doc_id) is None
        assert not path.exists()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_superadmin_cannot_list_patient_documents(client, tmp_path):
    db = SessionLocal()
    tenant = _tenant(db)
    superadmin = User(
        email=f"superadmin-list-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Platform admin",
        role="superadmin",
        tenant_id=None,
    )
    db.add(superadmin)
    db.commit()
    doc, _ = _seed_document(db, tmp_path, tenant.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: superadmin
    try:
        response = client.get(f"/api/v1/patient-documents/patient/{doc.patient_id}")
        assert response.status_code == 403
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_admin_can_list_patient_documents_only_in_own_tenant(client, tmp_path):
    db = SessionLocal()
    tenant_a = _tenant(db)
    tenant_b = _tenant(db)
    admin = User(
        email=f"admin-list-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant_a.id,
    )
    db.add(admin)
    db.commit()
    own_doc, _ = _seed_document(db, tmp_path, tenant_a.id)
    foreign_doc, _ = _seed_document(db, tmp_path, tenant_b.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        own = client.get(f"/api/v1/patient-documents/patient/{own_doc.patient_id}")
        assert own.status_code == 200, own.text
        assert [item["id"] for item in own.json()] == [own_doc.id]

        foreign = client.get(f"/api/v1/patient-documents/patient/{foreign_doc.patient_id}")
        assert foreign.status_code == 404
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()



def test_patient_document_upload_is_bounded_and_sanitizes_filename(
    client, tmp_path, monkeypatch
):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"upload-admin-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        payload = _valid_pdf_bytes()
        response = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Lab result"},
            files={"file": ("../../lab-result.pdf", payload, "application/pdf")},
        )
        assert response.status_code == 201, response.text
        saved = db.get(PatientDocument, response.json()["id"])
        assert saved is not None
        assert saved.file_name == "lab-result.pdf"
        assert saved.file_size == len(payload)
        assert saved.storage_backend == "filesystem"
        assert saved.file_data is None
        assert Path(saved.file_path).is_file()
        assert not (tmp_path / "patient_docs").exists()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_patient_document_upload_rejects_mime_spoof_and_invalid_date(
    client, tmp_path, monkeypatch
):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"upload-guard-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        bad_date = client.post(
            "/api/v1/patient-documents",
            data={
                "patient_id": str(seeded.patient_id),
                "title": "Invalid date",
                "document_date": "not-a-date",
            },
            files={"file": ("bad.pdf", _valid_pdf_bytes(), "application/pdf")},
        )
        assert bad_date.status_code == 422

        spoofed = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Spoofed"},
            files={"file": ("spoof.pdf", b"not a PDF", "application/pdf")},
        )
        assert spoofed.status_code == 415
        assert db.query(PatientDocument).filter(
            PatientDocument.patient_id == seeded.patient_id
        ).count() == 1
        patient_docs_dir = tmp_path / "patient_docs"
        assert not patient_docs_dir.exists() or not [p for p in patient_docs_dir.rglob("*") if p.is_file()]
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()



def test_admin_can_download_document_in_own_tenant(client, tmp_path, monkeypatch):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"download-admin-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    doc, path = _seed_document(db, tmp_path, tenant.id)
    path.write_bytes(b"%PDF-1.7\nprivate test document")
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.get(
            f"/api/v1/patient-documents/{doc.id}/download"
        )
        assert response.status_code == 200, response.text
        assert response.content == b"%PDF-1.7\nprivate test document"
        assert "attachment" in response.headers.get("content-disposition", "")
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()



def test_safe_upload_name_strips_windows_path_components():
    assert _safe_upload_name(r"C:\fakepath\..\medical.pdf") == "medical.pdf"
    assert _safe_upload_name("../../medical.pdf") == "medical.pdf"



def test_patient_document_storage_rejects_symlink_escape(tmp_path, monkeypatch):
    from app.api.v1.endpoints.patient_documents import _safe_document_directory
    from app.config.settings import settings

    root = tmp_path / "uploads"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (root / "patient_docs").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(root))

    with pytest.raises(ValueError):
        _safe_document_directory(123)


@pytest.mark.parametrize(
    ("payload", "mime", "expected_status"),
    [
        (b"", "application/pdf", 400),
        (b"not really a PDF", "application/pdf", 415),
        (b"%PDF-1.7\\n" + b"x" * (1024 * 1024 + 1), "application/pdf", 413),
        (b"not a PNG image", "image/png", 415),
    ],
)
def test_patient_document_upload_rejects_empty_oversized_and_malformed_files(
    client, tmp_path, monkeypatch, payload, mime, expected_status
):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"upload-invalid-{uuid.uuid4().hex}@example.com",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    initial_count = db.query(PatientDocument).count()
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Rejected upload"},
            files={"file": ("payload.bin", payload, mime)},
        )
        assert response.status_code == expected_status, response.text
        db.expire_all()
        assert db.query(PatientDocument).count() == initial_count
        patient_docs_dir = tmp_path / "patient_docs"
        assert not patient_docs_dir.exists() or not [
            item for item in patient_docs_dir.rglob("*") if item.is_file()
        ]
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_patient_document_upload_storage_failure_leaves_no_database_row_or_file(
    client, tmp_path, monkeypatch
):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"upload-storage-error-{uuid.uuid4().hex}@example.com",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    initial_count = db.query(PatientDocument).count()
    from sqlalchemy.orm import Session
    original_add = Session.add

    def fail_database_document_write(session, instance, _warn=True):
        if isinstance(instance, PatientDocument):
            raise OSError("simulated database storage failure")
        return original_add(session, instance, _warn=_warn)

    monkeypatch.setattr(Session, "add", fail_database_document_write)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Storage failure"},
            files={"file": ("valid.pdf", _valid_pdf_bytes(), "application/pdf")},
        )
        assert response.status_code == 503, response.text
        db.expire_all()
        assert db.query(PatientDocument).count() == initial_count
        patient_docs_dir = tmp_path / "patient_docs"
        assert not patient_docs_dir.exists() or not [
            item for item in patient_docs_dir.rglob("*") if item.is_file()
        ]
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_patient_document_upload_does_not_trust_filename_extension(
    client, tmp_path, monkeypatch
):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"upload-extension-{uuid.uuid4().hex}@example.com",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    initial_count = db.query(PatientDocument).filter(
        PatientDocument.tenant_id == tenant.id
    ).count()
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Extension mismatch"},
            files={"file": ("report.exe", _valid_pdf_bytes(), "application/pdf")},
        )
        assert response.status_code == 415, response.text
        db.expire_all()
        assert db.query(PatientDocument).filter(
            PatientDocument.tenant_id == tenant.id
        ).count() == initial_count
        patient_docs_dir = tmp_path / "patient_docs"
        assert not patient_docs_dir.exists() or not [
            item for item in patient_docs_dir.rglob("*") if item.is_file()
        ]
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_patient_document_database_failure_rolls_back_and_removes_stored_file(
    client, tmp_path, monkeypatch
):
    from app.api.v1.endpoints import patient_documents as patient_documents_endpoint
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(
        patient_documents_endpoint,
        "log_phi",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("audit database failure")),
    )
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"upload-db-error-{uuid.uuid4().hex}@example.com",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    initial_count = db.query(PatientDocument).count()
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Audit failure"},
            files={"file": ("valid.pdf", _valid_pdf_bytes(), "application/pdf")},
        )
        # Persistence/audit failures are translated into a safe service error;
        # internal exception details must not leak to the API caller.
        assert response.status_code == 503
        assert response.json()["detail"] == "Document storage is temporarily unavailable"
        db.expire_all()
        assert db.query(PatientDocument).count() == initial_count
        patient_docs_dir = tmp_path / "patient_docs"
        assert not patient_docs_dir.exists() or not [
            item for item in patient_docs_dir.rglob("*") if item.is_file()
        ]
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()



def test_doctor_can_access_documents_only_for_patients_with_own_medical_record(
    client, tmp_path, monkeypatch
):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    specialty = Specialty(name=f"Files-{uuid.uuid4().hex[:8]}")
    db.add(specialty)
    db.flush()

    doctor_user = User(
        email=f"assigned-doctor-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Assigned doctor",
        role="doctor",
        tenant_id=tenant.id,
    )
    other_doctor_user = User(
        email=f"other-doctor-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Other doctor",
        role="doctor",
        tenant_id=tenant.id,
    )
    db.add_all([doctor_user, other_doctor_user])
    db.flush()
    doctor = Doctor(
        user_id=doctor_user.id,
        tenant_id=tenant.id,
        specialty_id=specialty.id,
        license_number=f"LIC-{uuid.uuid4().hex[:8]}",
    )
    other_doctor = Doctor(
        user_id=other_doctor_user.id,
        tenant_id=tenant.id,
        specialty_id=specialty.id,
        license_number=f"LIC-{uuid.uuid4().hex[:8]}",
    )
    db.add_all([doctor, other_doctor])
    db.flush()

    doc, path = _seed_document(db, tmp_path, tenant.id)
    path.write_bytes(b"private medical document")
    db.add(MedicalRecord(
        patient_id=doc.patient_id,
        doctor_id=doctor.id,
        diagnosis="Confidential test diagnosis",
    ))
    db.commit()

    client.app.dependency_overrides[get_current_active_user] = lambda: doctor_user
    try:
        allowed = client.get(
            f"/api/v1/patient-documents/patient/{doc.patient_id}"
        )
        assert allowed.status_code == 200, allowed.text
        assert [item["id"] for item in allowed.json()] == [doc.id]

        download = client.get(f"/api/v1/patient-documents/{doc.id}/download")
        assert download.status_code == 200, download.text
        assert download.content == b"private medical document"

        client.app.dependency_overrides[get_current_active_user] = lambda: other_doctor_user
        denied = client.get(
            f"/api/v1/patient-documents/patient/{doc.patient_id}"
        )
        assert denied.status_code == 403
        denied_download = client.get(
            f"/api/v1/patient-documents/{doc.id}/download"
        )
        assert denied_download.status_code == 403
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_admin_cannot_download_document_from_another_tenant(client, tmp_path, monkeypatch):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant_a = _tenant(db)
    tenant_b = _tenant(db)
    admin = User(
        email=f"download-foreign-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant_a.id,
    )
    db.add(admin)
    db.commit()
    doc, path = _seed_document(db, tmp_path, tenant_b.id)
    path.write_bytes(b"foreign medical data")
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.get(f"/api/v1/patient-documents/{doc.id}/download")
        assert response.status_code == 404
        assert response.content != b"foreign medical data"
        assert path.exists()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_delete_document_never_follows_symlink_outside_upload_root(
    client, tmp_path, monkeypatch
):
    from app.config.settings import settings

    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    outside = tmp_path / "outside-private.pdf"
    outside.write_bytes(b"must never be deleted")
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"symlink-delete-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    doc, original_path = _seed_document(db, upload_root, tenant.id)
    original_path.unlink()
    link = upload_root / "patient_docs" / str(doc.patient_id) / "linked.pdf"
    link.parent.mkdir(parents=True)
    link.symlink_to(outside)
    doc.file_path = str(link)
    db.commit()
    doc_id = doc.id

    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        response = client.delete(f"/api/v1/patient-documents/{doc_id}")
        assert response.status_code == 204, response.text
        db.expire_all()
        assert db.get(PatientDocument, doc_id) is None
        assert outside.read_bytes() == b"must never be deleted"
        assert link.is_symlink()
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()


def test_uploaded_medical_document_roundtrips_through_configured_storage(client, tmp_path, monkeypatch):
    """The document payload is stored outside PostgreSQL and remains downloadable."""
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    db = SessionLocal()
    tenant = _tenant(db)
    admin = User(
        email=f"durable-upload-{uuid.uuid4().hex}@test.local",
        hashed_password="not-used",
        full_name="Clinic admin",
        role="admin",
        tenant_id=tenant.id,
    )
    db.add(admin)
    db.commit()
    seeded, _ = _seed_document(db, tmp_path, tenant.id)
    client.app.dependency_overrides[get_current_active_user] = lambda: admin
    try:
        payload = _valid_pdf_bytes()
        uploaded = client.post(
            "/api/v1/patient-documents",
            data={"patient_id": str(seeded.patient_id), "title": "Durable synthetic document"},
            files={"file": ("durable.pdf", payload, "application/pdf")},
        )
        assert uploaded.status_code == 201, uploaded.text
        doc = db.get(PatientDocument, uploaded.json()["id"])
        assert doc is not None
        assert doc.storage_backend == "filesystem"
        assert doc.file_data is None
        assert Path(doc.file_path).is_file()
        assert not (tmp_path / "patient_docs").exists()
        download = client.get(f"/api/v1/patient-documents/{doc.id}/download")
        assert download.status_code == 200, download.text
        assert download.content == payload
        assert download.headers["cache-control"] == "no-store"
    finally:
        client.app.dependency_overrides.pop(get_current_active_user, None)
        db.close()
