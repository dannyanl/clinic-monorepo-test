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

    def test_soft_deleted_appointment_cannot_be_updated(self, client, admin_token):
        did, pid = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 16:
            days_ahead = 7
        target = (now + timedelta(days=days_ahead)).replace(
            hour=16, minute=0, second=0, microsecond=0,
        )
        created = client.post("/api/v1/appointments", json={
            "doctor_id": did, "patient_id": pid, "starts_at": target.isoformat(),
        }, headers=_auth_header(admin_token))
        assert created.status_code == 201, created.text
        aid = created.json()["id"]
        deleted = client.delete(
            f"/api/v1/appointments/{aid}", headers=_auth_header(admin_token),
        )
        assert deleted.status_code == 204
        updated = client.patch(
            f"/api/v1/appointments/{aid}",
            json={"reason": "Alteración posterior al borrado"},
            headers=_auth_header(admin_token),
        )
        assert updated.status_code == 404


class TestAppointmentAuthorization:
    def test_invalid_status_is_rejected(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(hour=10, minute=0, second=0, microsecond=0)
        created = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": starts.isoformat(),
        })
        assert created.status_code == 201, created.text

        response = client.patch(
            f"/api/v1/appointments/{created.json()['id']}",
            headers=_auth_header(admin_token),
            json={"status": "paid"},
        )
        assert response.status_code == 400

    def test_patient_can_only_cancel_own_appointment(self, client, admin_token):
        uid = uuid.uuid4().hex[:10]
        specialties = client.get("/api/v1/specialties", headers=_auth_header(admin_token))
        specialty_id = specialties.json()[0]["id"] if specialties.json() else None
        if specialty_id is None:
            specialty_id = client.post(
                "/api/v1/specialties", headers=_auth_header(admin_token),
                json={"name": f"PatientGuard-{uid}"},
            ).json()["id"]
        doctor = client.post("/api/v1/doctors/", headers=_auth_header(admin_token), json={
            "email": f"patient-guard-doctor-{uid}@test.com",
            "full_name": "Patient Guard Doctor",
            "password": "SecurePass123!",
            "specialty_id": specialty_id,
            "license_number": f"PG-{uid}",
        })
        assert doctor.status_code == 201, doctor.text
        email = f"patient-guard-{uid}@test.com"
        patient = client.post("/api/v1/patients/", headers=_auth_header(admin_token), json={
            "email": email,
            "full_name": "Patient Guard",
            "password": "SecurePass123!",
        })
        assert patient.status_code == 201, patient.text
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 11:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(hour=11, minute=0, second=0, microsecond=0)
        schedule = client.post(
            f"/api/v1/doctors/{doctor.json()['id']}/schedules",
            headers=_auth_header(admin_token),
            json={"weekday": starts.weekday(), "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30},
        )
        assert schedule.status_code == 201, schedule.text
        created = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor.json()["id"],
            "patient_id": patient.json()["id"],
            "starts_at": starts.isoformat(),
        })
        assert created.status_code == 201, created.text

        login = client.post("/api/v1/auth/login", json={
            "email": email,
            "password": "SecurePass123!",
        })
        assert login.status_code == 200, login.text
        patient_headers = _auth_header(login.json()["access_token"])
        appointment_id = created.json()["id"]

        forbidden = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=patient_headers,
            json={"status": "completed"},
        )
        assert forbidden.status_code == 403

        notes = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=patient_headers,
            json={"notes": "Cambiar notas internas"},
        )
        assert notes.status_code == 403

        cancelled = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=patient_headers,
            json={"status": "cancelled"},
        )
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"


class TestAppointmentAvailabilityEnforcement:
    def _next_monday(self):
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 9:
            days_ahead = 7
        return (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )

    def test_direct_booking_outside_schedule_is_rejected(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        target = self._next_monday().replace(hour=18)
        response = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": target.isoformat(),
        })
        assert response.status_code == 409
        assert "outside the doctor's schedule" in response.json()["detail"]

    def test_direct_booking_during_doctor_absence_is_rejected(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        target = self._next_monday()
        absence = client.post(
            f"/api/v1/doctors/{doctor_id}/absences",
            headers=_auth_header(admin_token),
            json={
                "start_date": target.date().isoformat(),
                "end_date": target.date().isoformat(),
                "reason": "Prueba de ausencia",
            },
        )
        assert absence.status_code == 201, absence.text

        response = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": target.isoformat(),
        })
        assert response.status_code == 409
        assert "unavailable on the requested date" in response.json()["detail"]


class TestRecurringAppointments:
    def test_recurring_payload_creates_all_requested_occurrences(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )
        response = client.post("/api/v1/appointments/series", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": starts.isoformat(),
            "recurrence": "weekly",
            "occurrences": 3,
            "appointment_type": "consultation",
        })
        assert response.status_code == 201, response.text
        rows = response.json()
        assert len(rows) == 3
        dates = [datetime.fromisoformat(row["starts_at"]) for row in rows]
        assert (dates[1] - dates[0]).days == 7
        assert (dates[2] - dates[1]).days == 7

    def test_recurring_series_is_atomic_when_one_occurrence_conflicts(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )
        first = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": (starts + timedelta(days=7)).isoformat(),
        })
        assert first.status_code == 201, first.text

        response = client.post("/api/v1/appointments/series", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": starts.isoformat(),
            "recurrence": "weekly",
            "occurrences": 3,
        })
        assert response.status_code == 409
        history = client.get("/api/v1/appointments", headers=_auth_header(admin_token))
        assert history.status_code == 200
        matching = []
        for item in history.json():
            item_start = datetime.fromisoformat(item["starts_at"])
            if item_start.tzinfo is None:
                item_start = item_start.replace(tzinfo=UTC)
            if (
                item["doctor_id"] == doctor_id
                and starts <= item_start < starts + timedelta(days=21)
            ):
                matching.append(item)
        assert len(matching) == 1


class TestAppointmentCheckInAndDeletion:
    def test_check_in_requires_confirmed_status(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )
        created = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id, "patient_id": patient_id,
            "starts_at": starts.isoformat(),
        })
        assert created.status_code == 201, created.text
        response = client.post(
            f"/api/v1/appointments/{created.json()['id']}/check-in",
            headers=_auth_header(admin_token),
        )
        assert response.status_code == 409

    def test_completed_appointment_cannot_be_deleted(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 12:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=12, minute=0, second=0, microsecond=0,
        )
        created = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id, "patient_id": patient_id,
            "starts_at": starts.isoformat(),
        })
        assert created.status_code == 201, created.text
        appointment_id = created.json()["id"]
        confirmed = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=_auth_header(admin_token),
            json={"status": "confirmed"},
        )
        assert confirmed.status_code == 200, confirmed.text
        # Completion cannot skip reception check-in or the linked clinical note.
        premature = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=_auth_header(admin_token),
            json={"status": "completed"},
        )
        assert premature.status_code == 409, premature.text

        checked_in = client.post(
            f"/api/v1/appointments/{appointment_id}/check-in",
            headers=_auth_header(admin_token),
        )
        assert checked_in.status_code == 200, checked_in.text

        missing_record = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=_auth_header(admin_token),
            json={"status": "completed"},
        )
        assert missing_record.status_code == 409, missing_record.text

        record = client.post("/api/v1/medical-records", headers=_auth_header(admin_token), json={
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "appointment_id": appointment_id,
            "diagnosis": "Encounter completion test",
        })
        assert record.status_code == 201, record.text

        completed = client.patch(
            f"/api/v1/appointments/{appointment_id}",
            headers=_auth_header(admin_token),
            json={"status": "completed"},
        )
        assert completed.status_code == 200, completed.text

        deleted = client.delete(
            f"/api/v1/appointments/{appointment_id}",
            headers=_auth_header(admin_token),
        )
        assert deleted.status_code == 409
        detail = client.get(
            "/api/v1/appointments",
            headers=_auth_header(admin_token),
        )
        assert any(item["id"] == appointment_id for item in detail.json())


class TestAppointmentDetail:
    def test_get_appointment_detail_returns_authorized_record(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )
        created = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": starts.isoformat(),
        })
        assert created.status_code == 201, created.text

        detail = client.get(
            f"/api/v1/appointments/{created.json()['id']}",
            headers=_auth_header(admin_token),
        )
        assert detail.status_code == 200, detail.text
        assert detail.json()["id"] == created.json()["id"]
        assert detail.json()["patient_id"] == patient_id

    def test_get_appointment_detail_hides_unknown_ids(self, client, admin_token):
        response = client.get(
            "/api/v1/appointments/99999999",
            headers=_auth_header(admin_token),
        )
        assert response.status_code == 404


class TestTelemedicineBooking:
    def test_telemedicine_requires_doctor_acceptance(self, client, admin_token):
        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )
        payload = {
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": starts.isoformat(),
            "appointment_type": "telemedicine",
            "is_telemedicine": True,
        }
        rejected = client.post(
            "/api/v1/appointments",
            headers=_auth_header(admin_token),
            json=payload,
        )
        assert rejected.status_code == 409
        assert "does not accept telemedicine" in rejected.json()["detail"]

        enabled = client.patch(
            f"/api/v1/doctors/{doctor_id}",
            headers=_auth_header(admin_token),
            json={"accepts_telemedicine": True},
        )
        assert enabled.status_code == 200, enabled.text
        accepted = client.post(
            "/api/v1/appointments",
            headers=_auth_header(admin_token),
            json=payload,
        )
        assert accepted.status_code == 201, accepted.text
        assert accepted.json()["is_telemedicine"] is True
        assert accepted.json()["telemedicine_url"]


class TestAppointmentPHIAudit:
    def test_appointment_creation_writes_phi_access_event(self, client, admin_token):
        from app.database.database import SessionLocal
        from app.models import PHIAccessLog

        doctor_id, patient_id = _seed(client, admin_token)
        now = datetime.now(UTC)
        days_ahead = (0 - now.weekday()) % 7
        if days_ahead == 0 and now.hour >= 10:
            days_ahead = 7
        starts = (now + timedelta(days=days_ahead)).replace(
            hour=10, minute=0, second=0, microsecond=0,
        )
        response = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
            "doctor_id": doctor_id,
            "patient_id": patient_id,
            "starts_at": starts.isoformat(),
        })
        assert response.status_code == 201, response.text
        appointment_id = response.json()["id"]

        db = SessionLocal()
        try:
            event = db.query(PHIAccessLog).filter(
                PHIAccessLog.patient_id == patient_id,
                PHIAccessLog.resource == "appointment",
                PHIAccessLog.resource_id == appointment_id,
                PHIAccessLog.action == "create",
            ).first()
            assert event is not None
        finally:
            db.close()


def test_appointment_confirmation_notification_is_sent_after_confirmation_not_booking(
    client, admin_token
):
    from app.database.database import SessionLocal
    from app.models import NotificationLog

    doctor_id, patient_id = _seed(client, admin_token)
    from app.models import Patient
    db = SessionLocal()
    try:
        patient = db.get(Patient, patient_id)
        recipient = patient.user.email
    finally:
        db.close()

    now = datetime.now(UTC)
    days_ahead = (0 - now.weekday()) % 7
    if days_ahead == 0 and now.hour >= 10:
        days_ahead = 7
    starts = (now + timedelta(days=days_ahead)).replace(
        hour=10, minute=0, second=0, microsecond=0,
    )
    created = client.post("/api/v1/appointments", headers=_auth_header(admin_token), json={
        "doctor_id": doctor_id,
        "patient_id": patient_id,
        "starts_at": starts.isoformat(),
    })
    assert created.status_code == 201, created.text

    db = SessionLocal()
    try:
        assert db.query(NotificationLog).filter(
            NotificationLog.recipient == recipient,
            NotificationLog.subject == "Appointment Confirmation",
        ).count() == 0
    finally:
        db.close()

    confirmed = client.patch(
        f"/api/v1/appointments/{created.json()['id']}",
        headers=_auth_header(admin_token),
        json={"status": "confirmed"},
    )
    assert confirmed.status_code == 200, confirmed.text

    db = SessionLocal()
    try:
        assert db.query(NotificationLog).filter(
            NotificationLog.recipient == recipient,
            NotificationLog.subject == "Appointment Confirmation",
        ).count() == 1
    finally:
        db.close()
