from datetime import UTC, datetime, timedelta
import uuid

from tests.test_clinical_workflow_phase16 import _headers


def _seed_checked_in_visit(client, admin_token, receptionist_token, check_in=True):
    marker = uuid.uuid4().hex[:8]
    specialty = client.post("/api/v1/specialties", headers=_headers(admin_token), json={
        "name": f"Consultation-{marker}",
    })
    assert specialty.status_code == 201, specialty.text
    doctor = client.post("/api/v1/doctors/", headers=_headers(admin_token), json={
        "email": f"consult-doctor-{marker}@example.com",
        "full_name": "Consultation Test Doctor",
        "password": "SecurePass123!",
        "specialty_id": specialty.json()["id"],
        "license_number": f"CONS-{marker}",
    })
    assert doctor.status_code == 201, doctor.text
    doctor_id = doctor.json()["id"]
    schedule = client.post(f"/api/v1/doctors/{doctor_id}/schedules", headers=_headers(admin_token), json={
        "weekday": 0, "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30,
    })
    assert schedule.status_code == 201, schedule.text
    patient = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"consult-patient-{marker}@example.com",
        "full_name": "Consultation Test Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text

    now = datetime.now(UTC)
    days = (0 - now.weekday()) % 7
    if days == 0 and now.hour >= 10:
        days = 7
    starts = (now + timedelta(days=days)).replace(hour=10, minute=0, second=0, microsecond=0)
    appointment = client.post("/api/v1/appointments", headers=_headers(admin_token), json={
        "doctor_id": doctor_id, "patient_id": patient.json()["id"], "starts_at": starts.isoformat(),
    })
    assert appointment.status_code == 201, appointment.text
    appointment_id = appointment.json()["id"]
    confirmed = client.patch(f"/api/v1/appointments/{appointment_id}", headers=_headers(receptionist_token), json={
        "status": "confirmed",
    })
    assert confirmed.status_code == 200, confirmed.text
    login = client.post("/api/v1/auth/login", json={
        "email": f"consult-doctor-{marker}@example.com", "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    doctor_token = login.json()["access_token"]
    if check_in:
        checked_in = client.post(f"/api/v1/appointments/{appointment_id}/check-in", headers=_headers(doctor_token))
        assert checked_in.status_code == 200, checked_in.text
    return appointment_id, patient.json()["id"], doctor_id, doctor_token


def test_consultation_workflow_intake_vitals_close_and_lock(client, admin_token, receptionist_token):
    appointment_id, patient_id, doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    created = client.post("/api/v1/encounters", headers=_headers(doctor_token), json={
        "patient_id": patient_id,
        "appointment_id": appointment_id,
        "encounter_type": "consultation",
        "chief_complaint": "Synthetic headache complaint",
    })
    assert created.status_code == 201, created.text
    encounter_id = created.json()["id"]
    assert created.json()["status"] == "draft"

    receptionist_edit = client.patch(
        f"/api/v1/encounters/{encounter_id}/consultation",
        headers=_headers(receptionist_token),
        json={"assessment": "Reception must not edit clinical assessment"},
    )
    assert receptionist_edit.status_code == 403

    invalid_vitals = client.post(
        f"/api/v1/encounters/{encounter_id}/vitals",
        headers=_headers(doctor_token), json={"pain_score": 11},
    )
    assert invalid_vitals.status_code == 422
    no_measurements = client.post(
        f"/api/v1/encounters/{encounter_id}/vitals",
        headers=_headers(doctor_token), json={"notes": "No measurement"},
    )
    assert no_measurements.status_code == 422

    vital = client.post(
        f"/api/v1/encounters/{encounter_id}/vitals",
        headers=_headers(doctor_token),
        json={
            "systolic_bp": 120, "diastolic_bp": 80, "heart_rate": 72,
            "respiratory_rate": 16, "temperature_c": 36.7,
            "oxygen_saturation": 98, "weight_kg": 70.5,
            "height_cm": 172, "pain_score": 3,
        },
    )
    assert vital.status_code == 201, vital.text
    assert len(vital.json()["vitals"]) == 1

    incomplete = client.post(
        f"/api/v1/encounters/{encounter_id}/close",
        headers=_headers(doctor_token),
    )
    assert incomplete.status_code == 409
    assert set(incomplete.json()["detail"]["missing_fields"]) == {
        "assessment", "treatment_plan",
    }

    updated = client.patch(
        f"/api/v1/encounters/{encounter_id}/consultation",
        headers=_headers(doctor_token),
        json={
            "history_present_illness": "Synthetic symptom timeline",
            "medical_history": "Synthetic medical history reviewed",
            "surgical_history": "No reported prior surgery",
            "family_history": "Synthetic family history reviewed",
            "medication_history": "Medication list reconciled",
            "physical_exam": "Synthetic physical examination",
            "assessment": "Synthetic clinical assessment",
            "treatment_plan": "Synthetic treatment plan",
            "patient_instructions": "Synthetic patient instructions",
            "follow_up_plan": "Return if symptoms persist",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["history_present_illness"] == "Synthetic symptom timeline"

    closed = client.post(
        f"/api/v1/encounters/{encounter_id}/close",
        headers=_headers(doctor_token),
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "completed"
    assert closed.json()["closed_at"] is not None

    appointment = client.get(f"/api/v1/appointments/{appointment_id}", headers=_headers(admin_token))
    assert appointment.status_code == 200, appointment.text
    assert appointment.json()["status"] == "completed"

    edit_after_close = client.patch(
        f"/api/v1/encounters/{encounter_id}/consultation",
        headers=_headers(doctor_token), json={"assessment": "Attempt to alter closed note"},
    )
    assert edit_after_close.status_code == 409
    vitals_after_close = client.post(
        f"/api/v1/encounters/{encounter_id}/vitals",
        headers=_headers(doctor_token), json={"heart_rate": 80},
    )
    assert vitals_after_close.status_code == 409
    close_again = client.post(
        f"/api/v1/encounters/{encounter_id}/close",
        headers=_headers(doctor_token),
    )
    assert close_again.status_code == 409


def test_consultation_closure_requires_clinical_assessment_and_plan(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token,
    )
    created = client.post("/api/v1/encounters", headers=_headers(doctor_token), json={
        "patient_id": patient_id, "appointment_id": appointment_id,
    })
    assert created.status_code == 201, created.text
    response = client.post(
        f"/api/v1/encounters/{created.json()['id']}/close",
        headers=_headers(doctor_token),
    )
    assert response.status_code == 409
    assert "chief_complaint" in response.json()["detail"]["missing_fields"]



def test_consultation_cannot_start_before_patient_check_in(client, admin_token, receptionist_token):
    appointment_id, patient_id, _doctor_id, doctor_token = _seed_checked_in_visit(
        client, admin_token, receptionist_token, check_in=False,
    )
    explicit = client.post("/api/v1/encounters", headers=_headers(doctor_token), json={
        "patient_id": patient_id, "appointment_id": appointment_id,
    })
    assert explicit.status_code == 409, explicit.text

    implicit = client.post("/api/v1/encounters", headers=_headers(doctor_token), json={
        "patient_id": patient_id,
    })
    assert implicit.status_code == 403, implicit.text
