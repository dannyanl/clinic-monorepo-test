from datetime import UTC, datetime, timedelta

from tests.test_clinical_consultation_phase28 import _seed_checked_in_visit
from tests.test_clinical_workflow_phase16 import _headers


def test_operating_room_and_surgeon_cannot_be_double_booked(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    headers = _headers(doctor_token)
    scheduled_at = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    first_encounter = client.post("/api/v1/encounters", headers=headers, json={
        "patient_id": patient_id, "appointment_id": appointment_id, "encounter_type": "surgery",
    })
    assert first_encounter.status_code == 201, first_encounter.text
    payload = {
        "encounter_id": first_encounter.json()["id"], "operating_room": "OR-CONFLICT-TEST",
        "procedure_name": "Synthetic first procedure", "diagnosis": "Synthetic diagnosis",
        "scheduled_at": scheduled_at, "estimated_duration_minutes": 90,
    }
    first = client.post("/api/v1/surgical-cases", headers=headers, json=payload)
    assert first.status_code == 201, first.text

    second_encounter = client.post("/api/v1/encounters", headers=headers, json={
        "patient_id": patient_id, "encounter_type": "surgery",
    })
    assert second_encounter.status_code == 201, second_encounter.text
    payload["encounter_id"] = second_encounter.json()["id"]
    payload["procedure_name"] = "Synthetic overlapping procedure"
    conflict = client.post("/api/v1/surgical-cases", headers=headers, json=payload)
    assert conflict.status_code == 409
