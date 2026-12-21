from tests.test_clinical_consultation_phase28 import _seed_checked_in_visit
from tests.test_clinical_workflow_phase16 import _headers


def _emergency_setup(client, admin_token, receptionist_token):
    appointment_id, patient_id, doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    doctor = _headers(doctor_token)
    encounter = client.post("/api/v1/encounters", headers=doctor, json={
        "patient_id": patient_id, "appointment_id": appointment_id, "encounter_type": "emergency",
    })
    assert encounter.status_code == 201, encounter.text
    return doctor, patient_id, encounter.json()


def test_emergency_triage_treatment_reassessment_and_disposition(client, admin_token, receptionist_token):
    doctor, patient_id, encounter = _emergency_setup(client, admin_token, receptionist_token)
    created = client.post("/api/v1/emergency/visits", headers=doctor, json={
        "encounter_id": encounter["id"], "triage_system": "Synthetic local protocol",
        "acuity": 3, "chief_complaint": "Synthetic acute abdominal pain",
        "triage_notes": "Synthetic initial assessment",
    })
    assert created.status_code == 201, created.text
    visit = created.json()
    assert visit["patient_id"] == patient_id
    assert visit["status"] == "waiting"
    assert visit["events"][0]["event_type"] == "triage"

    duplicate = client.post("/api/v1/emergency/visits", headers=doctor, json={
        "encounter_id": encounter["id"], "triage_system": "Synthetic local protocol",
        "acuity": 3, "chief_complaint": "Duplicate synthetic arrival",
    })
    assert duplicate.status_code == 409

    reassessed = client.post(f"/api/v1/emergency/visits/{visit['id']}/retriage", headers=doctor, json={
        "triage_system": "Synthetic local protocol", "acuity": 2,
        "triage_notes": "Synthetic reassessment indicates higher priority",
    })
    assert reassessed.status_code == 200, reassessed.text
    assert reassessed.json()["acuity"] == 2
    assert len(reassessed.json()["events"]) == 2

    started = client.post(f"/api/v1/emergency/visits/{visit['id']}/start", headers=doctor, json={})
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "in_treatment"

    observation = client.post(f"/api/v1/emergency/visits/{visit['id']}/events", headers=doctor, json={
        "event_type": "observation", "description": "Synthetic monitored observation",
    })
    assert observation.status_code == 200, observation.text
    assert observation.json()["status"] == "observation"

    closed = client.post(f"/api/v1/emergency/visits/{visit['id']}/disposition", headers=doctor, json={
        "disposition": "home", "disposition_notes": "Synthetic discharge with follow-up instructions",
    })
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "resolved"
    assert closed.json()["disposition"] == "home"

    repeated = client.post(f"/api/v1/emergency/visits/{visit['id']}/disposition", headers=doctor, json={
        "disposition": "home", "disposition_notes": "Duplicate closure must be rejected",
    })
    assert repeated.status_code == 409


def test_emergency_disposition_requires_downstream_admission_or_surgery(client, admin_token, receptionist_token):
    doctor, _patient_id, encounter = _emergency_setup(client, admin_token, receptionist_token)
    created = client.post("/api/v1/emergency/visits", headers=doctor, json={
        "encounter_id": encounter["id"], "triage_system": "Synthetic protocol",
        "acuity": 4, "chief_complaint": "Synthetic minor injury",
    })
    assert created.status_code == 201, created.text
    visit_id = created.json()["id"]
    client.post(f"/api/v1/emergency/visits/{visit_id}/start", headers=doctor, json={})
    result = client.post(f"/api/v1/emergency/visits/{visit_id}/disposition", headers=doctor, json={
        "disposition": "admitted", "disposition_notes": "Synthetic referral to inpatient",
    })
    assert result.status_code == 409
