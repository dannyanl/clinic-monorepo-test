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
    return doctor, patient_id, encounter.json(), appointment_id, doctor_id


def test_emergency_triage_treatment_reassessment_and_disposition(client, admin_token, receptionist_token):
    doctor, patient_id, encounter, _appointment_id, _doctor_id = _emergency_setup(client, admin_token, receptionist_token)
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
    assert observation.status_code == 201, observation.text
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
    doctor, _patient_id, encounter, _appointment_id, _doctor_id = _emergency_setup(client, admin_token, receptionist_token)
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



def test_emergency_admission_keeps_shared_encounter_open_for_inpatient_discharge(client, admin_token, receptionist_token):
    doctor, patient_id, encounter, appointment_id, doctor_id = _emergency_setup(
        client, admin_token, receptionist_token,
    )
    admin = _headers(admin_token)
    visit = client.post("/api/v1/emergency/visits", headers=doctor, json={
        "encounter_id": encounter["id"], "triage_system": "Synthetic protocol",
        "acuity": 2, "chief_complaint": "Synthetic emergency requiring admission",
    })
    assert visit.status_code == 201, visit.text
    started = client.post(f"/api/v1/emergency/visits/{visit.json()['id']}/start", headers=doctor, json={})
    assert started.status_code == 200, started.text

    unit = client.post("/api/v1/inpatient/units", headers=admin, json={
        "name": f"Synthetic emergency ward {patient_id}", "unit_type": "emergency",
    })
    assert unit.status_code == 201, unit.text
    bed = client.post(f"/api/v1/inpatient/units/{unit.json()['id']}/beds", headers=admin, json={
        "bed_label": "E-201", "bed_type": "standard",
    })
    assert bed.status_code == 201, bed.text
    admission = client.post("/api/v1/inpatient/admissions", headers=doctor, json={
        "encounter_id": encounter["id"], "bed_id": bed.json()["id"],
        "attending_doctor_id": doctor_id, "admission_reason": "Synthetic emergency admission",
        "priority": "urgent",
    })
    assert admission.status_code == 201, admission.text

    closed = client.post(f"/api/v1/emergency/visits/{visit.json()['id']}/disposition", headers=doctor, json={
        "disposition": "admitted", "disposition_notes": "Transferred into the linked inpatient stay",
    })
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "resolved"

    encounter_after = client.get(f"/api/v1/encounters/{encounter['id']}", headers=doctor)
    assert encounter_after.status_code == 200, encounter_after.text
    assert encounter_after.json()["status"] != "completed"
    appointment_after = client.get(f"/api/v1/appointments/{appointment_id}", headers=admin)
    assert appointment_after.status_code == 200, appointment_after.text
    assert appointment_after.json()["status"] == "checked_in"
