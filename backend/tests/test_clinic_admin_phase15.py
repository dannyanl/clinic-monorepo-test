from uuid import uuid4


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_clinic_admin_service_catalog_locations_schedules_and_productivity(client, admin_token):
    headers = _headers(admin_token)

    location = client.post("/api/v1/locations", headers=headers, json={
        "name": f"Branch {uuid4().hex[:6]}",
        "address": "Main street 100",
        "phone": "+1 555 0100",
        "timezone": "America/New_York",
    })
    assert location.status_code == 201, location.text
    location_id = location.json()["id"]
    assert location.json()["timezone"] == "America/New_York"

    service = client.post("/api/v1/clinic-services", headers=headers, json={
        "name": f"General consultation {uuid4().hex[:5]}",
        "description": "Standard outpatient consultation",
        "category": "consultation",
        "duration_minutes": 30,
        "price": "45.00",
        "currency": "USD",
    })
    assert service.status_code == 201, service.text
    service_id = service.json()["id"]
    assert service.json()["price"] == "45.00"
    archived = client.delete(f"/api/v1/clinic-services/{service_id}", headers=headers)
    assert archived.status_code == 200, archived.text
    assert archived.json()["is_active"] is False

    specialty = client.post("/api/v1/specialties/", headers=headers, json={
        "name": f"Family Medicine {uuid4().hex[:5]}",
        "description": "Primary care",
    })
    assert specialty.status_code == 201, specialty.text

    doctor = client.post("/api/v1/staff", headers=headers, json={
        "email": f"phase15-{uuid4().hex[:8]}@clinic.app",
        "full_name": "Phase Fifteen Doctor",
        "password": "StrongDoctor!123",
        "role": "doctor",
        "specialty_id": specialty.json()["id"],
        "license_number": "TEST-CLINIC-15",
        "location_id": location_id,
        "consultation_fee": 45,
    })
    assert doctor.status_code == 201, doctor.text
    doctor_id = doctor.json()["doctor_id"]
    assert doctor.json()["location_id"] == location_id

    schedule = {
        "weekday": 0, "start_time": "09:00:00", "end_time": "12:00:00",
        "slot_minutes": 30, "location_id": location_id,
    }
    created_schedule = client.post(
        f"/api/v1/doctors/{doctor_id}/schedules", headers=headers, json=schedule
    )
    assert created_schedule.status_code == 201, created_schedule.text

    overlapping = {
        "weekday": 0, "start_time": "11:00:00", "end_time": "13:00:00",
        "slot_minutes": 30, "location_id": location_id,
    }
    conflict = client.post(
        f"/api/v1/doctors/{doctor_id}/schedules", headers=headers, json=overlapping
    )
    assert conflict.status_code == 409, conflict.text

    invalid_range = {
        "weekday": 0, "start_time": "13:00:00", "end_time": "12:00:00",
        "slot_minutes": 30, "location_id": location_id,
    }
    invalid = client.post(
        f"/api/v1/doctors/{doctor_id}/schedules", headers=headers, json=invalid_range
    )
    assert invalid.status_code == 422, invalid.text

    operations = client.get(
        "/api/v1/reports/clinic-operations",
        params={"from_date": "2026-01-01", "to_date": "2026-12-31"},
        headers=headers,
    )
    assert operations.status_code == 200, operations.text
    assert "appointments" in operations.json()
    assert "doctors" in operations.json()
    assert "locations" in operations.json()
