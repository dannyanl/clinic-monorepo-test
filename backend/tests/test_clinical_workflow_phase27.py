from tests.test_clinical_workflow_phase16 import _headers, _seed_completed_appointment


def test_encounter_core_persists_diagnoses_orders_procedures_and_referrals(
    client, admin_token, receptionist_token,
):
    appointment_id, patient_id, _patient_token = _seed_completed_appointment(
        client, admin_token, receptionist_token
    )
    appointment = client.get(
        f"/api/v1/appointments/{appointment_id}", headers=_headers(admin_token),
    )
    assert appointment.status_code == 200, appointment.text
    doctor_id = appointment.json()["doctor_id"]

    created = client.post("/api/v1/encounters", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_id,
        "appointment_id": appointment_id,
        "encounter_type": "consultation",
        "status": "in_progress",
        "chief_complaint": "Synthetic phase 27 complaint",
        "assessment": "Synthetic assessment",
        "treatment_plan": "Synthetic plan",
        "diagnoses": [{
            "code_system": "ICD-10",
            "code": "Z00.0",
            "display": "Encounter for general examination",
            "is_primary": True,
        }],
        "orders": [{
            "order_type": "laboratory",
            "description": "Synthetic complete blood count",
            "priority": "routine",
        }],
        "procedures": [{"name": "Synthetic procedure", "order_index": 0}],
        "referrals": [{"reason": "Synthetic referral reason", "urgency": "routine"}],
    })
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["patient_id"] == patient_id
    assert body["appointment_id"] == appointment_id
    assert len(body["diagnoses"]) == 1
    assert len(body["orders"]) == 1
    assert len(body["procedures"]) == 1
    assert body["procedures"][0]["order_id"] == body["orders"][0]["id"]
    assert len(body["referrals"]) == 1

    listed = client.get(
        "/api/v1/encounters",
        headers=_headers(receptionist_token),
        params={"patient_id": patient_id},
    )
    assert listed.status_code == 200, listed.text
    assert any(item["id"] == body["id"] for item in listed.json())
    detail = client.get(f"/api/v1/encounters/{body['id']}", headers=_headers(admin_token))
    assert detail.status_code == 200, detail.text
    assert detail.json()["diagnoses"][0]["code"] == "Z00.0"

    duplicate = client.post("/api/v1/encounters", headers=_headers(admin_token), json={
        "patient_id": patient_id, "doctor_id": doctor_id, "appointment_id": appointment_id,
    })
    assert duplicate.status_code == 409


def test_encounter_core_rejects_invalid_clinical_types(client, admin_token):
    response = client.post("/api/v1/encounters", headers=_headers(admin_token), json={
        "patient_id": 1, "doctor_id": 1, "encounter_type": "unknown-care-type",
    })
    assert response.status_code == 422



def test_doctor_cannot_open_encounter_without_an_assigned_patient_appointment(
    client, admin_token,
):
    from uuid import uuid4

    marker = uuid4().hex[:8]
    specialty = client.post("/api/v1/specialties", headers=_headers(admin_token), json={
        "name": f"Unassigned-{marker}",
    })
    assert specialty.status_code == 201, specialty.text
    doctor = client.post("/api/v1/doctors/", headers=_headers(admin_token), json={
        "email": f"unassigned-doctor-{marker}@example.com",
        "full_name": "Unassigned Test Doctor",
        "password": "SecurePass123!",
        "specialty_id": specialty.json()["id"],
        "license_number": f"UN-{marker}",
    })
    assert doctor.status_code == 201, doctor.text
    patient = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"unassigned-patient-{marker}@example.com",
        "full_name": "Unassigned Test Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text

    login = client.post("/api/v1/auth/login", json={
        "email": f"unassigned-doctor-{marker}@example.com",
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    response = client.post("/api/v1/encounters", headers=_headers(login.json()["access_token"]), json={
        "patient_id": patient.json()["id"],
        "encounter_type": "consultation",
    })
    assert response.status_code == 403, response.text
