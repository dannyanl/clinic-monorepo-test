"""EHR ownership and appointment-linkage security tests."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_doctor(client, admin_token, suffix):
    specialties = client.get("/api/v1/specialties", headers=_headers(admin_token))
    specialty_id = specialties.json()[0]["id"] if specialties.status_code == 200 and specialties.json() else None
    if specialty_id is None:
        response = client.post(
            "/api/v1/specialties", headers=_headers(admin_token),
            json={"name": f"EHR-{suffix}"},
        )
        assert response.status_code == 201, response.text
        specialty_id = response.json()["id"]
    email = f"ehr-doctor-{suffix}@test.com"
    response = client.post("/api/v1/doctors/", headers=_headers(admin_token), json={
        "email": email,
        "full_name": f"EHR Doctor {suffix}",
        "password": "SecurePass123!",
        "specialty_id": specialty_id,
        "license_number": f"EHR-{suffix}",
    })
    assert response.status_code == 201, response.text
    return response.json()["id"], email


def _create_patient(client, admin_token, suffix):
    response = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"ehr-patient-{suffix}@test.com",
        "full_name": "EHR Test Patient",
        "password": "SecurePass123!",
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _next_monday():
    now = datetime.now(UTC)
    days = (0 - now.weekday()) % 7
    if days == 0 and now.hour >= 10:
        days = 7
    return (now + timedelta(days=days)).replace(
        hour=10, minute=0, second=0, microsecond=0,
    )


def _schedule(client, admin_token, doctor_id, starts):
    response = client.post(
        f"/api/v1/doctors/{doctor_id}/schedules",
        headers=_headers(admin_token),
        json={
            "weekday": starts.weekday(),
            "start_time": "09:00",
            "end_time": "17:00",
            "slot_minutes": 30,
        },
    )
    assert response.status_code == 201, response.text


def test_medical_record_cannot_be_linked_to_another_doctors_appointment(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_a, _ = _create_doctor(client, admin_token, suffix + "a")
    doctor_b, _ = _create_doctor(client, admin_token, suffix + "b")
    patient_id = _create_patient(client, admin_token, suffix)
    starts = _next_monday()
    _schedule(client, admin_token, doctor_a, starts)

    appointment = client.post("/api/v1/appointments", headers=_headers(admin_token), json={
        "doctor_id": doctor_a,
        "patient_id": patient_id,
        "starts_at": starts.isoformat(),
    })
    assert appointment.status_code == 201, appointment.text

    response = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_b,
        "appointment_id": appointment.json()["id"],
        "diagnosis": "Test diagnosis",
    })
    assert response.status_code == 409
    assert "does not match" in response.json()["detail"]


def test_doctor_cannot_edit_another_doctors_medical_record(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_a, _ = _create_doctor(client, admin_token, suffix + "a")
    doctor_b, email_b = _create_doctor(client, admin_token, suffix + "b")
    patient_id = _create_patient(client, admin_token, suffix)

    record = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_a,
        "diagnosis": "Original diagnosis",
    })
    assert record.status_code == 201, record.text

    login = client.post("/api/v1/auth/login", json={
        "email": email_b,
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    doctor_headers = _headers(login.json()["access_token"])

    response = client.patch(
        f"/api/v1/medical-records/{record.json()['id']}",
        headers=doctor_headers,
        json={"diagnosis": "Unauthorized edit"},
    )
    assert response.status_code == 403



def test_doctor_can_only_read_own_patient_records(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_a, _ = _create_doctor(client, admin_token, suffix + "a")
    _, email_b = _create_doctor(client, admin_token, suffix + "b")
    patient_id = _create_patient(client, admin_token, suffix)

    record = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_a,
        "diagnosis": "Private diagnosis",
    })
    assert record.status_code == 201, record.text

    login = client.post("/api/v1/auth/login", json={
        "email": email_b,
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    doctor_headers = _headers(login.json()["access_token"])

    listing = client.get(
        f"/api/v1/medical-records/patient/{patient_id}", headers=doctor_headers,
    )
    assert listing.status_code == 200, listing.text
    assert listing.json() == []

    detail = client.get(
        f"/api/v1/medical-records/{record.json()['id']}", headers=doctor_headers,
    )
    assert detail.status_code == 404, detail.text



def test_attachment_cannot_be_linked_to_another_patients_record(client, admin_token):
    suffix = uuid4().hex[:10]
    patient_a = _create_patient(client, admin_token, suffix + "a")
    patient_b = _create_patient(client, admin_token, suffix + "b")
    doctor_id, _ = _create_doctor(client, admin_token, suffix + "d")

    record_b = client.post(
        "/api/v1/medical-records",
        headers=_headers(admin_token),
        json={"patient_id": patient_b, "doctor_id": doctor_id, "diagnosis": "Private"},
    )
    assert record_b.status_code == 201, record_b.text

    response = client.post(
        "/api/v1/files/upload",
        headers=_headers(admin_token),
        data={"patient_id": str(patient_a), "record_id": str(record_b.json()["id"])},
        files={"file": ("record.pdf", b"%PDF-1.7\\nprivate", "application/pdf")},
    )
    assert response.status_code == 404, response.text



def test_doctor_cannot_download_another_doctors_prescription_pdf(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_a, _ = _create_doctor(client, admin_token, suffix + "a")
    _, doctor_b_email = _create_doctor(client, admin_token, suffix + "b")
    patient_id = _create_patient(client, admin_token, suffix)

    record = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_a,
        "diagnosis": "Private prescription record",
    })
    assert record.status_code == 201, record.text

    login = client.post("/api/v1/auth/login", json={
        "email": doctor_b_email, "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    response = client.get(
        f"/api/v1/medical-records/{record.json()['id']}/pdf",
        headers=_headers(login.json()["access_token"]),
    )
    assert response.status_code == 404, response.text


def test_public_prescription_verification_does_not_return_patient_or_drug_details(client, admin_token):
    from app.services import signed_links

    suffix = uuid4().hex[:10]
    doctor_id, _ = _create_doctor(client, admin_token, suffix + "d")
    patient_id = _create_patient(client, admin_token, suffix)
    record = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_id,
        "diagnosis": "Confidential diagnosis",
    })
    assert record.status_code == 201, record.text

    token = signed_links.make({"record_id": record.json()["id"]}, salt="rx.verify")
    response = client.get(f"/api/v1/verify-prescription/{token}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["valid"] is True
    assert "patient" not in body
    assert "items" not in body
    assert "diagnosis" not in body


def test_doctor_patient_directory_and_search_are_assignment_scoped(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_a, doctor_a_email = _create_doctor(client, admin_token, suffix + "a")
    doctor_b, _ = _create_doctor(client, admin_token, suffix + "b")
    patient_a = _create_patient(client, admin_token, suffix + "a")
    patient_b = _create_patient(client, admin_token, suffix + "b")

    for doctor_id, patient_id in ((doctor_a, patient_a), (doctor_b, patient_b)):
        created = client.post(
            "/api/v1/medical-records",
            headers=_headers(admin_token),
            json={"patient_id": patient_id, "doctor_id": doctor_id, "diagnosis": "Private"},
        )
        assert created.status_code == 201, created.text

    login = client.post("/api/v1/auth/login", json={
        "email": doctor_a_email, "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    headers = _headers(login.json()["access_token"])

    directory = client.get("/api/v1/patients/", headers=headers)
    assert directory.status_code == 200, directory.text
    directory_ids = {item["id"] for item in directory.json()}
    assert patient_a in directory_ids
    assert patient_b not in directory_ids

    foreign_detail = client.get(f"/api/v1/patients/{patient_b}", headers=headers)
    assert foreign_detail.status_code == 404

    search = client.get("/api/v1/search?q=Patient", headers=headers)
    assert search.status_code == 200, search.text
    search_ids = {item["id"] for item in search.json()["patients"]}
    assert patient_b not in search_ids


def test_clinical_vitals_are_saved_and_bmi_is_calculated(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_id, _ = _create_doctor(client, admin_token, suffix)
    patient_id = _create_patient(client, admin_token, suffix)
    created = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id, "doctor_id": doctor_id, "diagnosis": "Routine examination",
        "systolic_bp_mm_hg": 120, "diastolic_bp_mm_hg": 80, "heart_rate_bpm": 72,
        "respiratory_rate_min": 16, "temperature_celsius": 36.7,
        "oxygen_saturation_pct": 98, "weight_kg": 72, "height_cm": 180,
    })
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["systolic_bp_mm_hg"] == 120
    assert body["diastolic_bp_mm_hg"] == 80
    assert body["heart_rate_bpm"] == 72
    assert body["oxygen_saturation_pct"] == 98
    assert body["bmi"] == 22.2
    detail = client.get(f"/api/v1/medical-records/{body['id']}", headers=_headers(admin_token))
    assert detail.status_code == 200, detail.text
    assert detail.json()["temperature_celsius"] == 36.7
    assert detail.json()["weight_kg"] == 72


def test_clinical_vitals_reject_out_of_range_and_incomplete_blood_pressure(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_id, _ = _create_doctor(client, admin_token, suffix)
    patient_id = _create_patient(client, admin_token, suffix)
    base = {"patient_id": patient_id, "doctor_id": doctor_id}
    invalid_range = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        **base, "oxygen_saturation_pct": 101,
    })
    assert invalid_range.status_code == 422
    incomplete_pressure = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        **base, "systolic_bp_mm_hg": 120,
    })
    assert incomplete_pressure.status_code == 422
    invalid_pressure = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        **base, "systolic_bp_mm_hg": 70, "diastolic_bp_mm_hg": 90,
    })
    assert invalid_pressure.status_code == 422


def test_partial_vital_update_preserves_blood_pressure_consistency(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_id, _ = _create_doctor(client, admin_token, suffix)
    patient_id = _create_patient(client, admin_token, suffix)
    created = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id, "doctor_id": doctor_id,
        "systolic_bp_mm_hg": 120, "diastolic_bp_mm_hg": 80,
    })
    assert created.status_code == 201, created.text
    rejected = client.patch(f"/api/v1/medical-records/{created.json()['id']}",
        headers=_headers(admin_token), json={"systolic_bp_mm_hg": 70})
    assert rejected.status_code == 422
    updated = client.patch(f"/api/v1/medical-records/{created.json()['id']}",
        headers=_headers(admin_token), json={"systolic_bp_mm_hg": 130})
    assert updated.status_code == 200, updated.text
    assert updated.json()["systolic_bp_mm_hg"] == 130
    assert updated.json()["diastolic_bp_mm_hg"] == 80


def test_medical_record_persists_icd_classification_codes(client, admin_token):
    suffix = uuid4().hex[:10]
    doctor_id, _ = _create_doctor(client, admin_token, suffix)
    patient_id = _create_patient(client, admin_token, suffix)

    response = client.post("/api/v1/medical-records", headers=_headers(admin_token), json={
        "patient_id": patient_id,
        "doctor_id": doctor_id,
        "diagnosis": "Routine examination",
        "icd10_code": "Z00.0",
        "icd11_code": "QA00",
    })
    assert response.status_code == 201, response.text
    assert response.json()["icd10_code"] == "Z00.0"
    assert response.json()["icd11_code"] == "QA00"
