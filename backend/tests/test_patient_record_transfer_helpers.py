from types import SimpleNamespace

from app.api.v1.endpoints.patient_record_transfers import _same_network, _snapshot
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


def test_transfer_snapshot_never_contains_private_file_storage_fields():
    document = PatientDocument(
        id=3, patient_id=4, tenant_id=5, title="Synthetic referral",
        file_path="/private/internal/path", file_name="referral.pdf",
        file_data=b"synthetic-content", storage_backend="database",
    )
    snapshot = _snapshot(document)
    assert snapshot["title"] == "Synthetic referral"
    assert "file_path" not in snapshot
    assert "file_data" not in snapshot
    assert "storage_backend" in snapshot
