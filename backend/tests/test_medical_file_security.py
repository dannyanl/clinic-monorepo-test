import io

import pytest
from fastapi import UploadFile
from starlette.datastructures import Headers

from app.api.v1.endpoints.files import _safe_attachment_name
from app.config.settings import settings
from app.services import storage_service
from app.services.storage_service import open_for_download, save_upload
from app.services.medical_file_validation import validate_medical_upload


def _valid_pdf_bytes():
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()



def test_open_for_download_rejects_paths_outside_upload_root(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    outside = tmp_path / "private.pdf"
    outside.write_bytes(b"secret")
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    with pytest.raises(PermissionError):
        open_for_download(str(outside))


def test_open_for_download_returns_existing_file_inside_upload_root(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    stored = upload_root / "patient_1" / "file.pdf"
    stored.parent.mkdir()
    stored.write_bytes(b"%PDF-1.7")
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    assert open_for_download(str(stored)) == stored.resolve()


def test_save_upload_rejects_path_traversal_subdirectory(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    upload = UploadFile(
        file=io.BytesIO(b"content"),
        filename="file.pdf",
        headers=Headers({"content-type": "application/pdf"}),
    )

    with pytest.raises(ValueError):
        save_upload(upload, subdir="../outside")


def test_attachment_filename_strips_windows_path_components():
    assert _safe_attachment_name(r"C:\fakepath\..\medical.pdf") == "medical.pdf"


def test_save_upload_rejects_symlinked_subdirectory_escape(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    outside = tmp_path / "outside"
    upload_root.mkdir()
    outside.mkdir()
    (upload_root / "patient_1").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))
    upload = UploadFile(
        file=io.BytesIO(b"content"),
        filename="file.pdf",
        headers=Headers({"content-type": "application/pdf"}),
    )

    with pytest.raises(ValueError):
        save_upload(upload, subdir="patient_1")


def test_save_upload_removes_partial_file_when_storage_copy_fails(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))
    upload = UploadFile(
        file=io.BytesIO(b"partial medical data"),
        filename="record.pdf",
        headers=Headers({"content-type": "application/pdf"}),
    )

    def fail_after_partial_copy(source, destination):
        destination.write(source.read(7))
        raise OSError("simulated storage failure")

    monkeypatch.setattr(storage_service.shutil, "copyfileobj", fail_after_partial_copy)

    with pytest.raises(OSError, match="simulated storage failure"):
        save_upload(upload, subdir="patient_123")

    patient_dir = upload_root / "patient_123"
    assert not patient_dir.exists() or list(patient_dir.iterdir()) == []



def test_open_for_download_rejects_symlink_to_another_file_inside_upload_root(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    patient_a = upload_root / "patient_1"
    patient_b = upload_root / "patient_2"
    patient_a.mkdir()
    patient_b.mkdir()
    private_file = patient_b / "private.pdf"
    private_file.write_bytes(b"%PDF-1.7")
    link = patient_a / "shared.pdf"
    link.symlink_to(private_file)

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    with pytest.raises(ValueError):
        open_for_download(str(link))


def test_save_upload_rejects_symlinked_subdirectory_inside_upload_root(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    other_patient = upload_root / "patient_2"
    other_patient.mkdir()
    (upload_root / "patient_1").symlink_to(other_patient, target_is_directory=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))
    upload = UploadFile(
        file=io.BytesIO(b"content"),
        filename="file.pdf",
        headers=Headers({"content-type": "application/pdf"}),
    )

    with pytest.raises(ValueError):
        save_upload(upload, subdir="patient_1")


@pytest.mark.parametrize(
    ("payload", "mime", "expected_status"),
    [
        (b"", "application/pdf", 400),
        (b"not a PDF", "application/pdf", 415),
        (b"not a PNG image", "image/png", 415),
        (b"%PDF-1.7\\n" + b"x" * (1024 * 1024 + 1), "application/pdf", 413),
    ],
)
def test_attachment_upload_rejects_empty_oversized_and_malformed_files(
    tmp_path, monkeypatch, payload, mime, expected_status
):
    import asyncio
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.api.v1.endpoints import files as files_endpoint

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    monkeypatch.setattr(files_endpoint, "_authorize_patient", lambda *args, **kwargs: None)
    monkeypatch.setattr(files_endpoint, "_validate_record_link", lambda *args, **kwargs: None)

    class FakeDB:
        def __init__(self):
            self.add_called = False

        def get(self, model, object_id):
            return SimpleNamespace(id=object_id, tenant_id=7)

        def add(self, value):
            self.add_called = True

    upload = UploadFile(
        file=io.BytesIO(payload),
        filename="payload.bin",
        headers=Headers({"content-type": mime}),
    )
    db = FakeDB()
    user = SimpleNamespace(id=5, role="admin")

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            files_endpoint.upload(
                request=None,
                file=upload,
                patient_id=123,
                record_id=None,
                user=user,
                db=db,
            )
        )

    assert exc.value.status_code == expected_status
    assert not db.add_called
    assert not [item for item in tmp_path.rglob("*") if item.is_file()]


def test_attachment_upload_database_failure_rolls_back_and_removes_stored_file(
    tmp_path, monkeypatch
):
    import asyncio
    from types import SimpleNamespace

    from app.api.v1.endpoints import files as files_endpoint

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(files_endpoint, "_authorize_patient", lambda *args, **kwargs: None)
    monkeypatch.setattr(files_endpoint, "_validate_record_link", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        files_endpoint,
        "log_phi",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("audit database failure")),
    )

    class FakeDB:
        def __init__(self):
            self.rollback_called = False

        def get(self, model, object_id):
            return SimpleNamespace(id=object_id, tenant_id=7)

        def add(self, value):
            self.attachment = value

        def flush(self):
            self.attachment.id = 99

        def refresh(self, value):
            return None

        def rollback(self):
            self.rollback_called = True

    db = FakeDB()
    upload = UploadFile(
        file=io.BytesIO(_valid_pdf_bytes()),
        filename="record.pdf",
        headers=Headers({"content-type": "application/pdf"}),
    )

    with pytest.raises(RuntimeError, match="audit database failure"):
        asyncio.run(
            files_endpoint.upload(
                request=None,
                file=upload,
                patient_id=123,
                record_id=None,
                user=type("UserStub", (), {"id": 5, "role": "admin"})(),
                db=db,
            )
        )

    assert db.rollback_called
    assert not [item for item in tmp_path.rglob("*") if item.is_file()]


def test_strict_validator_accepts_real_pdf_and_rejects_extension_mismatch():
    valid = _valid_pdf_bytes()
    assert validate_medical_upload("scan.pdf", "application/pdf", valid)
    assert not validate_medical_upload("scan.exe", "application/pdf", valid)
    assert not validate_medical_upload("scan.pdf", "image/png", valid)


def test_strict_validator_rejects_pdf_polyglot_trailing_payload():
    valid = _valid_pdf_bytes()
    assert not validate_medical_upload("scan.pdf", "application/pdf", valid + b"\\nPK\\x03\\x04malicious zip payload")


def test_strict_validator_rejects_header_only_pdf():
    assert not validate_medical_upload("scan.pdf", "application/pdf", b"%PDF-1.7\\n")


@pytest.mark.parametrize("mime, filename", [
    ("image/jpeg", "photo.jpg"),
    ("image/png", "photo.png"),
    ("image/webp", "photo.webp"),
])
def test_strict_validator_accepts_real_images(mime, filename):
    from PIL import Image
    image = Image.new("RGB", (2, 2), "white")
    output = io.BytesIO()
    image.save(output, format={"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}[mime])
    assert validate_medical_upload(filename, mime, output.getvalue())


def test_strict_validator_rejects_image_polyglot_trailing_payload():
    from PIL import Image
    image = Image.new("RGB", (2, 2), "white")
    output = io.BytesIO()
    image.save(output, format="PNG")
    assert not validate_medical_upload("photo.png", "image/png", output.getvalue() + b"%PDF-1.7")


def test_strict_validator_rejects_legacy_doc_until_supported_parser_exists():
    assert not validate_medical_upload(
        "legacy.doc", "application/msword", b"\\xd0\\xcf\\x11\\xe0\\xa1\\xb1\\x1a\\xe1" + b"x" * 64
    )


def test_s3_storage_roundtrip_and_delete(monkeypatch):
    from types import SimpleNamespace

    objects = {}

    class FakeS3:
        def put_object(self, Bucket, Key, Body, **kwargs):
            objects[(Bucket, Key)] = bytes(Body)

        def get_object(self, Bucket, Key):
            return {"Body": io.BytesIO(objects[(Bucket, Key)])}

        def delete_object(self, Bucket, Key):
            objects.pop((Bucket, Key), None)

        def head_bucket(self, Bucket):
            assert Bucket == "clinix-private-storage"

    monkeypatch.setattr(settings, "S3_ENDPOINT", "https://s3.us-east-005.backblazeb2.com")
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "clinix-private-storage")
    monkeypatch.setattr(settings, "S3_REGION", "us-east-005")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY_ID", "test-key-id")
    monkeypatch.setattr(settings, "S3_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.setattr(storage_service, "_s3_client", lambda: FakeS3())

    storage_path, size = storage_service.save_bytes(
        b"synthetic medical document",
        subdir="tenant_2/patient_10",
        filename="scan.pdf",
        content_type="application/pdf",
    )
    assert storage_path.startswith("s3://clinix-private-storage/")
    assert size == len(b"synthetic medical document")
    assert storage_service.read_stored_file(storage_path) == b"synthetic medical document"

    storage_service.delete_stored_file(storage_path)
    with pytest.raises(KeyError):
        storage_service.read_stored_file(storage_path)


def test_s3_storage_rejects_bucket_mismatch(monkeypatch):
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "clinix-private-storage")
    with pytest.raises(PermissionError):
        storage_service.read_stored_file("s3://another-bucket/private/file.pdf")
