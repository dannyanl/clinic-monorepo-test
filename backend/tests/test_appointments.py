"""Tests for appointments CRUD endpoints."""
import uuid
from datetime import UTC, datetime, timedelta


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _seed(client, token):
    """Create specialty + doctor + schedule + patient. Return (doctor_id, patient_id)."""
    uid = uuid.uuid4().hex[:10]
    # Specialty
    sr = client.get("/api/v1/specialties", headers=_auth_header(token))
    sid = sr.json()[0]["id"] if sr.status_code == 200 and sr.json() else None
    if not sid:
        sid = client.post("/api/v1/specialties", json={"name": f"GenMed-{uid}"},
                          headers=_auth_header(token)).json()["id"]

    # Doctor
    dr = client.post("/api/v1/doctors/", json={
        "email": f"apptdoc-{uid}@test.com",
        "full_name": "Dr. Appt",
        "password": "SecurePass123!",
        "specialty_id": sid,
        "license_number": f"MED-APPT-{uid}",
    }, headers=_auth_header(token))
    assert dr.status_code == 201, dr.text
    did = dr.json()["id"]

    # Schedule: Monday 09:00–17:00, 30 min slots
    client.post(f"/api/v1/doctors/{did}/schedules", json={
        "weekday": 0, "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30,
    }, headers=_auth_header(token))

    # Patient
    pr = client.post("/api/v1/patients/", json={
        "email": f"apptpat-{uid}@test.com",
        "full_name": "Paciente Appt",
        "password": "SecurePass123!",
    }, headers=_auth_header(token))
    assert pr.status_code == 201, pr.text
    pid = pr.json()["id"]
    return did, pid


class TestAppointmentList:
    def test_list_requires_auth(self, client):
        r = client.get("/api/v1/appointments")
        assert r.status_code in (401, 403)

    def test_list_empty_initially(self, client, admin_token):
        r = client.get("/api/v1/appointments", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert isinstance(r.json(), list)


class TestAppointmentCreate:
    def test_create_appointment(self, client, admin_token):
        did, pid = _seed(client, admin_token)
        # Next Monday at 10:00 UTC
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        target = (now + timedelta(days=days_ahead)).replace(hour=10, minute=0, second=0, microsecond=0)
        r = client.post("/api/v1/appointments", json={
            "doctor_id": did,
            "patient_id": pid,
            "starts_at": target.isoformat(),
            "reason": "Consulta general",
        }, headers=_auth_header(admin_token))
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["doctor_id"] == did
        assert body["patient_id"] == pid
        assert body["status"] == "pending"
        assert body["reason"] == "Consulta general"

    def test_create_appointment_overlap(self, client, admin_token):
        did, pid = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 11:
            days_ahead = 7
        target = (now + timedelta(days=days_ahead)).replace(hour=11, minute=0, second=0, microsecond=0)
        payload = {
            "doctor_id": did,
            "patient_id": pid,
            "starts_at": target.isoformat(),
        }
        r1 = client.post("/api/v1/appointments", json=payload, headers=_auth_header(admin_token))
        assert r1.status_code == 201, r1.text
        # Same slot again → conflict
        r2 = client.post("/api/v1/appointments", json=payload, headers=_auth_header(admin_token))
        assert r2.status_code == 409

    def test_create_missing_doctor(self, client, admin_token):
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        target = (now + timedelta(days=days_ahead)).replace(hour=10, minute=0, second=0, microsecond=0)
        r = client.post("/api/v1/appointments", json={
            "doctor_id": 99999, "patient_id": 1, "starts_at": target.isoformat(),
        }, headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestAppointmentUpdate:
    def test_update_status(self, client, admin_token):
        did, pid = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 14:
            days_ahead = 7
        target = (now + timedelta(days=days_ahead)).replace(hour=14, minute=0, second=0, microsecond=0)
        cr = client.post("/api/v1/appointments", json={
            "doctor_id": did, "patient_id": pid, "starts_at": target.isoformat(),
        }, headers=_auth_header(admin_token))
        aid = cr.json()["id"]
        r = client.patch(f"/api/v1/appointments/{aid}", json={"status": "confirmed"},
                         headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert r.json()["status"] == "confirmed"

    def test_cancel_appointment(self, client, admin_token):
        did, pid = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 15:
            days_ahead = 7
        target = (now + timedelta(days=days_ahead)).replace(hour=15, minute=0, second=0, microsecond=0)
        cr = client.post("/api/v1/appointments", json={
            "doctor_id": did, "patient_id": pid, "starts_at": target.isoformat(),
        }, headers=_auth_header(admin_token))
        aid = cr.json()["id"]
        r = client.patch(f"/api/v1/appointments/{aid}",
                         json={"status": "cancelled"}, headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert r.json()["status"] == "cancelled"

    def test_update_nonexistent(self, client, admin_token):
        r = client.patch("/api/v1/appointments/99999", json={"status": "confirmed"},
                         headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestAppointmentDelete:
    def test_soft_delete(self, client, admin_token):
        did, pid = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 16:
            days_ahead = 7
        target = (now + timedelta(days=days_ahead)).replace(hour=16, minute=0, second=0, microsecond=0)
        cr = client.post("/api/v1/appointments", json={
            "doctor_id": did, "patient_id": pid, "starts_at": target.isoformat(),
        }, headers=_auth_header(admin_token))
        aid = cr.json()["id"]
        r = client.delete(f"/api/v1/appointments/{aid}", headers=_auth_header(admin_token))
        assert r.status_code == 204
        # Should not appear in list
        lr = client.get("/api/v1/appointments", headers=_auth_header(admin_token))
        ids = [a["id"] for a in lr.json()]
        assert aid not in ids
