from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.v1.endpoints.patient_record_transfers import (
    _decision_allowed,
    _next_transfer_status,
    _same_network,
    _snapshot,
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


def test_snapshot_uses_explicit_allowlist_and_excludes_storage_metadata():
    document = PatientDocument(
        id=3, patient_id=4, tenant_id=5, title="Synthetic referral",
        file_path="/private/internal/path", file_name="referral.pdf",
        file_data=b"synthetic-content", storage_backend="database",
    )
    snapshot = _snapshot(document, "patient_document")
    assert snapshot == {"title": "Synthetic referral"}
    assert not {"id", "patient_id", "tenant_id", "file_path", "file_name",
                "file_data", "storage_backend"}.intersection(snapshot)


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
