from tests.test_clinical_consultation_phase28 import _seed_checked_in_visit
from tests.test_clinical_workflow_phase16 import _headers


def _lab_setup(client, admin_token, receptionist_token):
    appointment_id, patient_id, doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    doctor = _headers(doctor_token)
    encounter = client.post("/api/v1/encounters", headers=doctor, json={
        "patient_id": patient_id, "appointment_id": appointment_id,
        "encounter_type": "consultation",
    })
    assert encounter.status_code == 201, encounter.text
    admin = _headers(admin_token)
    catalog = client.post("/api/v1/laboratory/catalog", headers=admin, json={
        "code": f" CBC-{patient_id}", "name": "Synthetic complete blood count",
        "specimen_type": "EDTA blood", "unit": "10^9/L", "reference_range": "4.0-11.0",
    })
    assert catalog.status_code == 201, catalog.text
    order = client.post("/api/v1/laboratory/orders", headers=admin, json={
        "encounter_id": encounter.json()["id"], "test_id": catalog.json()["id"],
        "priority": "urgent", "instructions": "Synthetic test only",
    })
    assert order.status_code == 201, order.text
    return admin, doctor, order.json(), catalog.json()


def test_laboratory_order_specimen_result_and_verification(client, admin_token, receptionist_token):
    admin, _doctor, order, _test = _lab_setup(client, admin_token, receptionist_token)
    order_id = order["id"]

    premature = client.post(f"/api/v1/laboratory/orders/{order_id}/results", headers=admin, json={
        "numeric_value": 7.2,
    })
    assert premature.status_code == 409

    collected = client.post(f"/api/v1/laboratory/orders/{order_id}/collect", headers=admin, json={
        "barcode": f"SYN-{order_id}-001",
    })
    assert collected.status_code == 200, collected.text
    assert collected.json()["specimen"]["status"] == "collected"

    received = client.post(f"/api/v1/laboratory/orders/{order_id}/receive", headers=admin, json={})
    assert received.status_code == 200, received.text
    assert received.json()["status"] == "processing"

    entered = client.post(f"/api/v1/laboratory/orders/{order_id}/results", headers=admin, json={
        "numeric_value": 7.2, "unit": "10^9/L", "reference_range": "4.0-11.0",
        "critical_flag": True,
    })
    assert entered.status_code == 201, entered.text
    assert entered.json()["status"] == "result_pending"
    assert entered.json()["results"][-1]["status"] == "draft"

    verified = client.post(f"/api/v1/laboratory/orders/{order_id}/verify", headers=admin, json={})
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "completed"
    assert verified.json()["results"][-1]["status"] == "verified"
    assert verified.json()["results"][-1]["verified_by_id"] is not None
    assert any(event["event_type"] == "critical_result_acknowledgement_required" for event in verified.json()["events"])
    acknowledged = client.post(f"/api/v1/laboratory/orders/{order_id}/critical-acknowledgement", headers=admin, json={})
    assert acknowledged.status_code == 200, acknowledged.text
    assert any(event["event_type"] == "critical_result_acknowledged" for event in acknowledged.json()["events"])
    repeated_ack = client.post(f"/api/v1/laboratory/orders/{order_id}/critical-acknowledgement", headers=admin, json={})
    assert repeated_ack.status_code == 409


def test_laboratory_specimen_rejection_and_barcode_uniqueness(client, admin_token, receptionist_token):
    admin, _doctor, order, _test = _lab_setup(client, admin_token, receptionist_token)
    order_id = order["id"]
    collected = client.post(f"/api/v1/laboratory/orders/{order_id}/collect", headers=admin, json={
        "barcode": f"SYN-REJECT-{order_id}",
    })
    assert collected.status_code == 200, collected.text
    rejected = client.post(f"/api/v1/laboratory/orders/{order_id}/receive", headers=admin, json={
        "rejected": True, "rejection_reason": "Synthetic hemolysis",
    })
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["specimen"]["rejection_reason"] == "Synthetic hemolysis"
    cannot_result = client.post(f"/api/v1/laboratory/orders/{order_id}/results", headers=admin, json={
        "value_text": "Synthetic result",
    })
    assert cannot_result.status_code == 409


def test_laboratory_verified_result_amendment_preserves_prior_value(client, admin_token, receptionist_token):
    admin, _doctor, order, _test = _lab_setup(client, admin_token, receptionist_token)
    order_id = order["id"]
    client.post(f"/api/v1/laboratory/orders/{order_id}/collect", headers=admin, json={
        "barcode": f"SYN-AMEND-{order_id}",
    })
    client.post(f"/api/v1/laboratory/orders/{order_id}/receive", headers=admin, json={})
    first = client.post(f"/api/v1/laboratory/orders/{order_id}/results", headers=admin, json={
        "numeric_value": 6.1, "unit": "10^9/L",
    })
    assert first.status_code == 201, first.text
    client.post(f"/api/v1/laboratory/orders/{order_id}/verify", headers=admin, json={})

    amended = client.post(f"/api/v1/laboratory/orders/{order_id}/amendments", headers=admin, json={
        "numeric_value": 6.8, "unit": "10^9/L",
        "amendment_reason": "Synthetic transcription correction",
    })
    assert amended.status_code == 201, amended.text
    results = amended.json()["results"]
    assert len(results) == 2
    assert results[0]["numeric_value"] == 6.1
    assert results[0]["status"] == "verified"
    assert results[1]["numeric_value"] == 6.8
    assert results[1]["amendment_reason"] == "Synthetic transcription correction"
    assert results[1]["amended_from_id"] == results[0]["id"]


def test_laboratory_order_cancellation_is_a_terminal_state(client, admin_token, receptionist_token):
    admin, _doctor, order, _test = _lab_setup(client, admin_token, receptionist_token)
    order_id = order["id"]
    cancelled = client.post(f"/api/v1/laboratory/orders/{order_id}/cancel", headers=admin, json={
        "reason": "Synthetic duplicate order",
    })
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    cannot_collect = client.post(f"/api/v1/laboratory/orders/{order_id}/collect", headers=admin, json={
        "barcode": f"SYN-CANCEL-{order_id}",
    })
    assert cannot_collect.status_code == 409
    repeated = client.post(f"/api/v1/laboratory/orders/{order_id}/cancel", headers=admin, json={
        "reason": "Repeated cancellation",
    })
    assert repeated.status_code == 409
