from datetime import UTC, datetime, timedelta

from tests.test_clinical_consultation_phase28 import _seed_checked_in_visit
from tests.test_clinical_workflow_phase16 import _headers


def _create_case(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    encounter = client.post("/api/v1/encounters", headers=_headers(doctor_token), json={
        "patient_id": patient_id, "appointment_id": appointment_id,
        "encounter_type": "surgery", "chief_complaint": "Synthetic surgical indication",
    })
    assert encounter.status_code == 201, encounter.text
    response = client.post("/api/v1/surgical-cases", headers=_headers(doctor_token), json={
        "encounter_id": encounter.json()["id"], "operating_room": "OR-TEST",
        "procedure_name": "Synthetic procedure", "diagnosis": "Synthetic diagnosis",
        "scheduled_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
        "estimated_duration_minutes": 90,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"], doctor_token, appointment_id, encounter.json()["id"]


def test_surgical_lifecycle_requires_checklist_consent_report_and_recovery(client, admin_token, receptionist_token):
    case_id, token, appointment_id, encounter_id = _create_case(
        client, admin_token, receptionist_token,
    )
    headers = _headers(token)
    blocked = client.post(f"/api/v1/surgical-cases/{case_id}/start", headers=headers, json={
        "anesthesia_type": "General",
    })
    assert blocked.status_code == 409

    consent = client.post(f"/api/v1/surgical-cases/{case_id}/consent", headers=headers, json={"confirmed": True})
    assert consent.status_code == 200, consent.text
    preop = client.patch(f"/api/v1/surgical-cases/{case_id}/preoperative", headers=headers, json={
        "preoperative_assessment": "Synthetic preoperative assessment",
        "asa_class": 2, "fasting_confirmed": True,
        "allergies_reviewed": True, "identity_site_verified": True,
    })
    assert preop.status_code == 200, preop.text
    assert preop.json()["status"] == "preop_ready"

    started = client.post(f"/api/v1/surgical-cases/{case_id}/start", headers=headers, json={
        "anesthesia_type": "General", "anesthesia_notes": "Synthetic anesthesia record",
    })
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "in_progress"

    invalid_material = client.post(f"/api/v1/surgical-cases/{case_id}/materials", headers=headers, json={
        "item_name": "Synthetic implant", "quantity": -1,
    })
    assert invalid_material.status_code == 422
    material = client.post(f"/api/v1/surgical-cases/{case_id}/materials", headers=headers, json={
        "item_name": "Synthetic implant", "quantity": 1, "lot_number": "LOT-TEST-001",
    })
    assert material.status_code == 201, material.text

    now = datetime.now(UTC)
    operative = client.patch(f"/api/v1/surgical-cases/{case_id}/intraoperative", headers=headers, json={
        "operative_report": "Synthetic operative report",
        "incision_at": now.isoformat(),
        "closure_at": (now + timedelta(minutes=40)).isoformat(),
    })
    assert operative.status_code == 200, operative.text
    recovery = client.post(f"/api/v1/surgical-cases/{case_id}/recovery", headers=headers, json={
        "consciousness": "Alert", "airway_status": "Stable", "pain_score": 2,
        "recovery_notes": "Synthetic recovery assessment", "discharge_ready": False,
    })
    assert recovery.status_code == 200, recovery.text
    blocked_complete = client.post(f"/api/v1/surgical-cases/{case_id}/complete", headers=headers)
    assert blocked_complete.status_code == 409

    readiness = client.patch(f"/api/v1/surgical-cases/{case_id}/recovery", headers=headers, json={
        "consciousness": "Alert", "airway_status": "Stable", "pain_score": 1,
        "recovery_notes": "Synthetic recovery reassessment",
        "vital_signs_summary": "Synthetic stable observations", "discharge_ready": True,
    })
    assert readiness.status_code == 200, readiness.text
    completed = client.post(f"/api/v1/surgical-cases/{case_id}/complete", headers=headers)
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"

    encounter = client.get(f"/api/v1/encounters/{encounter_id}", headers=headers)
    assert encounter.status_code == 200
    assert encounter.json()["status"] == "completed"
    appointment = client.get(f"/api/v1/appointments/{appointment_id}", headers=_headers(admin_token))
    assert appointment.status_code == 200
    assert appointment.json()["status"] == "completed"


def test_surgical_case_rejects_consultation_encounter_and_receptionist_write(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    encounter = client.post("/api/v1/encounters", headers=_headers(doctor_token), json={
        "patient_id": patient_id, "appointment_id": appointment_id, "encounter_type": "consultation",
    })
    assert encounter.status_code == 201
    payload = {
        "encounter_id": encounter.json()["id"], "operating_room": "OR-X",
        "procedure_name": "Synthetic procedure", "diagnosis": "Synthetic diagnosis",
        "scheduled_at": datetime.now(UTC).isoformat(),
    }
    response = client.post("/api/v1/surgical-cases", headers=_headers(doctor_token), json=payload)
    assert response.status_code == 404
    denied = client.post("/api/v1/surgical-cases", headers=_headers(receptionist_token), json=payload)
    assert denied.status_code == 403
