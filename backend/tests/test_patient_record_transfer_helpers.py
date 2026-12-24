from types import SimpleNamespace

from app.api.v1.endpoints.patient_record_transfers import (
    _as_utc,
    _decision_allowed,
    _next_transfer_status,
    _same_network,
    _snapshot,
    _snapshot_payload,
)
from app.models import PatientDocument


def test_same_network_is_not_a_transfer_boundary():
    a = SimpleNamespace(id=10, network_id=7)
    b = SimpleNamespace(id=11, network_id=7)
    assert _same_network(a, b) is True


def test_different_networks_require_explicit_transfer():
    a = SimpleNamespace(id=10, network_id=7)
    b = SimpleNamespace(id=11, network_id=8)
    assert _same_network(a, b) is False


def test_standalone_clinics_are_independent_scopes():
    a = SimpleNamespace(id=10, network_id=None)
    b = SimpleNamespace(id=11, network_id=None)
    assert _same_network(a, b) is False


def test_snapshot_exposes_safe_attachment_metadata_but_excludes_storage_references():
    document = PatientDocument(
        id=3, patient_id=4, tenant_id=5, title="Synthetic referral",
        file_path="/private/internal/path", file_name="referral.pdf",
        file_data=b"synthetic-content", storage_backend="database",
    )
    snapshot = _snapshot(document, "patient_document")
    assert snapshot == {"file_name": "referral.pdf", "title": "Synthetic referral"}
    assert not {"id", "patient_id", "tenant_id", "file_path", "file_name",
                "file_data", "storage_backend"}.intersection(snapshot)


def test_patient_document_review_checksum_binds_binary_bytes_without_storage_paths():
    import hashlib

    document = PatientDocument(
        id=9, patient_id=4, tenant_id=5, title="Synthetic referral",
        file_path="private/internal/path", file_data=b"synthetic-pdf-bytes",
        file_name="referral.pdf", file_size=19, mime_type="application/pdf",
    )
    payload, serialized, checksum = _snapshot_payload(document, "patient_document")
    assert payload["attachment_sha256"] == hashlib.sha256(b"synthetic-pdf-bytes").hexdigest()
    assert payload["attachment_size"] == 19
    assert "file_path" not in payload
    assert "file_data" not in payload
    assert checksum == hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def test_unknown_resource_type_exports_nothing():
    obj = SimpleNamespace(id=1, patient_id=2, tenant_id=3, notes="private")
    assert _snapshot(obj, "unregistered_resource") == {}


def test_partial_approval_can_be_completed_without_reimporting_existing_items():
    candidates = {("medical_record", "1"), ("lab_result", "9"), ("patient_document", "3")}
    already_imported = {("medical_record", "1")}
    newly_approved = {("lab_result", "9")}
    assert _next_transfer_status(candidates, already_imported | newly_approved) == "approved_partially"
    assert _next_transfer_status(candidates, candidates) == "transferred"


def test_partial_transfer_only_allows_more_approvals():
    row = SimpleNamespace(status="approved_partially")
    assert _decision_allowed(row, "approve", True) is True
    assert _decision_allowed(row, "reject", True) is False
    assert _decision_allowed(row, "clarification", True) is False


def test_untransferred_request_can_be_rejected_or_clarified():
    row = SimpleNamespace(status="under_review")
    assert _decision_allowed(row, "reject", False) is True
    assert _decision_allowed(row, "clarification", False) is True


def test_terminal_transfer_request_cannot_be_changed():
    row = SimpleNamespace(status="transferred")
    assert _decision_allowed(row, "approve", True) is False


def test_network_admin_grant_is_limited_to_its_exact_network_scope():
    from uuid import uuid4
    from app.database.database import SessionLocal
    from app.models import Tenant, TenantNetwork, TenantNetworkAdmin, User
    from app.api.v1.endpoints.patient_record_transfers import _is_admin

    db = SessionLocal()
    created_ids = {"tenants": [], "networks": [], "grants": []}
    try:
        user = db.query(User).filter(User.role != "superadmin").first()
        assert user is not None
        network_a = TenantNetwork(name=f"transfer-a-{uuid4().hex[:8]}")
        network_b = TenantNetwork(name=f"transfer-b-{uuid4().hex[:8]}")
        db.add_all([network_a, network_b])
        db.flush()
        clinic_a = Tenant(slug=f"transfer-a-{uuid4().hex[:8]}", name="Transfer A",
                          plan="starter", status="active", network_id=network_a.id)
        clinic_a_sibling = Tenant(slug=f"transfer-a2-{uuid4().hex[:8]}", name="Transfer A sibling",
                                  plan="starter", status="active", network_id=network_a.id)
        clinic_b = Tenant(slug=f"transfer-b-{uuid4().hex[:8]}", name="Transfer B",
                          plan="starter", status="active", network_id=network_b.id)
        db.add_all([clinic_a, clinic_a_sibling, clinic_b])
        db.flush()
        # A tenant-specific grant inside a network must work for that clinic
        # without silently becoming a network-wide grant.
        grant = TenantNetworkAdmin(user_id=user.id, network_id=None, tenant_id=clinic_a.id, is_active=True)
        db.add(grant)
        db.commit()
        created_ids = {"tenants": [clinic_a.id, clinic_a_sibling.id, clinic_b.id],
                       "networks": [network_a.id, network_b.id], "grants": [grant.id]}
        assert _is_admin(db, user, clinic_a) is True
        assert _is_admin(db, user, clinic_a_sibling) is False
        assert _is_admin(db, user, clinic_b) is False
    finally:
        for grant_id in created_ids["grants"]:
            row = db.get(TenantNetworkAdmin, grant_id)
            if row:
                db.delete(row)
        for tenant_id in created_ids["tenants"]:
            row = db.get(Tenant, tenant_id)
            if row:
                db.delete(row)
        for network_id in created_ids["networks"]:
            row = db.get(TenantNetwork, network_id)
            if row:
                db.delete(row)
        db.commit()
        db.close()


def test_every_transfer_allowlist_field_exists_on_its_source_model():
    from app.api.v1.endpoints.patient_record_transfers import DIRECT, NESTED, TRANSFER_FIELDS

    models = dict(DIRECT)
    models.update({kind: definition[0] for kind, definition in NESTED.items()})
    assert set(TRANSFER_FIELDS) == set(models)
    for resource_type, fields in TRANSFER_FIELDS.items():
        missing = sorted(field for field in fields if not hasattr(models[resource_type], field))
        assert not missing, f"{resource_type} contains unknown export fields: {missing}"



def test_naive_database_expiry_datetime_is_normalized_as_utc():
    from datetime import datetime, timezone

    naive = datetime(2026, 12, 24, 1, 0, 0)
    normalized = _as_utc(naive)
    assert normalized.tzinfo == timezone.utc
    assert normalized == datetime(2026, 12, 24, 1, 0, 0, tzinfo=timezone.utc)


def test_aware_database_expiry_datetime_is_converted_to_utc():
    from datetime import datetime, timedelta, timezone

    local = timezone(timedelta(hours=-5))
    value = datetime(2026, 12, 23, 20, 0, 0, tzinfo=local)
    assert _as_utc(value) == datetime(2026, 12, 24, 1, 0, 0, tzinfo=timezone.utc)


def test_transfer_preview_checksum_matches_canonical_snapshot():
    import hashlib
    from types import SimpleNamespace

    record = SimpleNamespace(title="Synthetic document", description="Synthetic preview")
    payload, serialized, checksum = _snapshot_payload(record, "patient_document")
    assert payload == {"description": "Synthetic preview", "title": "Synthetic document"}
    assert checksum == hashlib.sha256(serialized.encode("utf-8")).hexdigest()



def test_destination_import_deduplication_keys_include_patient_scope():
    from app.api.v1.endpoints.patient_record_transfers import _destination_import_keys

    class FakeQuery:
        def __init__(self):
            self.filters = None
        def filter_by(self, **kwargs):
            self.filters = kwargs
            return self
        def all(self):
            return [("medical_record", "12")]

    class FakeDB:
        def __init__(self):
            self.query_result = FakeQuery()
        def query(self, *_columns):
            return self.query_result

    db = FakeDB()
    keys = _destination_import_keys(db, destination_tenant_id=20,
                                    source_tenant_id=10, patient_id=7)
    assert keys == {("medical_record", "12")}
    assert db.query_result.filters == {
        "destination_tenant_id": 20, "source_tenant_id": 10, "patient_id": 7
    }
