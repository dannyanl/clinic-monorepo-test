"""Tenant-isolation tests for patient document deletion."""
import uuid

from app.api.v1.dependencies.auth import get_current_active_user
from app.database.database import SessionLocal
from app.models import Patient, PatientDocument, Tenant, User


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


def test_admin_can_delete_document_in_own_tenant(client, tmp_path):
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
