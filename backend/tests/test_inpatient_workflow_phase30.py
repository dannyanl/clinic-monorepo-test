from tests.test_clinical_consultation_phase28 import _seed_checked_in_visit
from tests.test_clinical_workflow_phase16 import _headers


def _setup_admission(client, admin_token, receptionist_token):
    appointment_id, patient_id, doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    admin_headers = _headers(admin_token)
    doctor_headers = _headers(doctor_token)
    unit = client.post("/api/v1/inpatient/units", headers=admin_headers, json={
        "name": f"Synthetic general ward {patient_id}", "unit_type": "general",
    })
    assert unit.status_code == 201, unit.text
    bed_a = client.post(f"/api/v1/inpatient/units/{unit.json()['id']}/beds",
                        headers=admin_headers, json={"bed_label": "G-101"})
    bed_b = client.post(f"/api/v1/inpatient/units/{unit.json()['id']}/beds",
                        headers=admin_headers, json={"bed_label": "G-102"})
    assert bed_a.status_code == 201, bed_a.text
    assert bed_b.status_code == 201, bed_b.text
    encounter = client.post("/api/v1/encounters", headers=doctor_headers, json={
        "patient_id": patient_id, "appointment_id": appointment_id, "encounter_type": "inpatient",
    })
    assert encounter.status_code == 201, encounter.text
    admission = client.post("/api/v1/inpatient/admissions", headers=doctor_headers, json={
        "encounter_id": encounter.json()["id"], "bed_id": bed_a.json()["id"],
        "attending_doctor_id": doctor_id, "admission_reason": "Synthetic admission for integration test",
        "priority": "urgent",
    })
    assert admission.status_code == 201, admission.text
    return admin_headers, doctor_headers, patient_id, appointment_id, unit.json(), bed_a.json(), bed_b.json(), encounter.json(), admission.json()


def test_inpatient_admission_nursing_transfer_and_discharge_lifecycle(client, admin_token, receptionist_token):
    admin, doctor, patient_id, appointment_id, _unit, bed_a, bed_b, encounter, admission = _setup_admission(
        client, admin_token, receptionist_token,
    )
    admission_id = admission["id"]

    beds = client.get("/api/v1/inpatient/beds", headers=admin)
    assert beds.status_code == 200, beds.text
    assert next(x for x in beds.json() if x["id"] == bed_a["id"])["occupied"] is True

    note = client.post(f"/api/v1/inpatient/admissions/{admission_id}/nursing-notes",
                       headers=doctor, json={
        "note_type": "progress", "shift": "day",
        "note": "Synthetic nursing progress note", "observations": "Stable synthetic observations",
        "pain_score": 2,
    })
    assert note.status_code == 201, note.text
    assert note.json()["recorded_by_id"] is not None

    blocked = client.patch(f"/api/v1/inpatient/beds/{bed_a['id']}/status",
                           headers=admin, json={"status": "maintenance"})
    assert blocked.status_code == 409

    transfer = client.post(f"/api/v1/inpatient/admissions/{admission_id}/transfers",
                           headers=doctor, json={
        "to_bed_id": bed_b["id"], "reason": "Synthetic transfer for capacity balancing",
    })
    assert transfer.status_code == 201, transfer.text
    current = client.get(f"/api/v1/inpatient/admissions/{admission_id}", headers=doctor)
    assert current.status_code == 200, current.text
    assert current.json()["current_bed_id"] == bed_b["id"]
    assert len(current.json()["transfers"]) == 1
    assert len(current.json()["nursing_notes"]) == 1

    discharge = client.post(f"/api/v1/inpatient/admissions/{admission_id}/discharge",
                            headers=doctor, json={
        "discharge_summary": "Synthetic discharge summary with clinical course and outcome.",
        "discharge_condition": "stable",
        "discharge_instructions": "Synthetic follow-up and medication instructions.",
    })
    assert discharge.status_code == 200, discharge.text
    assert discharge.json()["status"] == "discharged"
    assert discharge.json()["discharged_by_id"] is not None

    closed_encounter = client.get(f"/api/v1/encounters/{encounter['id']}", headers=doctor)
    assert closed_encounter.status_code == 200, closed_encounter.text
    assert closed_encounter.json()["status"] == "completed"
    completed_appointment = client.get(f"/api/v1/appointments/{appointment_id}", headers=admin)
    assert completed_appointment.status_code == 200, completed_appointment.text
    assert completed_appointment.json()["status"] == "completed"

    beds_after = client.get("/api/v1/inpatient/beds", headers=admin).json()
    assert next(x for x in beds_after if x["id"] == bed_a["id"])["occupied"] is False
    assert next(x for x in beds_after if x["id"] == bed_b["id"])["occupied"] is False

    late_note = client.post(f"/api/v1/inpatient/admissions/{admission_id}/nursing-notes",
                            headers=doctor, json={"note": "Late note after discharge"})
    assert late_note.status_code == 409
    duplicate_discharge = client.post(f"/api/v1/inpatient/admissions/{admission_id}/discharge",
                                      headers=doctor, json={
        "discharge_summary": "Second discharge summary must be rejected.",
        "discharge_condition": "stable", "discharge_instructions": "Do not repeat discharge.",
    })
    assert duplicate_discharge.status_code == 409


def test_inpatient_admission_rejects_occupied_bed_and_second_active_stay(client, admin_token, receptionist_token):
    _admin, doctor, _patient_id, _appointment_id, _unit, bed_a, bed_b, encounter, _admission = _setup_admission(
        client, admin_token, receptionist_token,
    )
    occupied = client.post("/api/v1/inpatient/admissions", headers=doctor, json={
        "encounter_id": encounter["id"], "bed_id": bed_a["id"],
        "admission_reason": "Synthetic attempt to reuse an occupied bed",
    })
    assert occupied.status_code == 409, occupied.text

    second_bed = client.post("/api/v1/inpatient/admissions", headers=doctor, json={
        "encounter_id": encounter["id"], "bed_id": bed_b["id"],
        "admission_reason": "Synthetic duplicate active stay",
    })
    assert second_bed.status_code == 409, second_bed.text

def test_inpatient_admission_requires_inpatient_encounter(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    admin = _headers(admin_token)
    doctor = _headers(doctor_token)
    unit = client.post("/api/v1/inpatient/units", headers=admin, json={
        "name": "Synthetic admission validation ward", "unit_type": "general",
    })
    assert unit.status_code == 201, unit.text
    bed = client.post(f"/api/v1/inpatient/units/{unit.json()['id']}/beds",
                      headers=admin, json={"bed_label": "V-101"})
    assert bed.status_code == 201, bed.text
    consultation = client.post("/api/v1/encounters", headers=doctor, json={
        "patient_id": patient_id, "appointment_id": appointment_id, "encounter_type": "consultation",
    })
    assert consultation.status_code == 201, consultation.text
    wrong_type = client.post("/api/v1/inpatient/admissions", headers=doctor, json={
        "encounter_id": consultation.json()["id"], "bed_id": bed.json()["id"],
        "admission_reason": "Consultation encounter cannot be admitted as inpatient",
    })
    assert wrong_type.status_code == 409, wrong_type.text
