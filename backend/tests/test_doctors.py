"""Tests for doctors CRUD endpoints."""
import uuid


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _ensure_specialty(client, token):
    """Get or create a specialty."""
    r = client.get("/api/v1/specialties", headers=_auth_header(token))
    if r.status_code == 200 and len(r.json()) > 0:
        return r.json()[0]["id"]
    r = client.post("/api/v1/specialties", json={"name": "Cardiología"},
                     headers=_auth_header(token))
    if r.status_code in (200, 201):
        return r.json()["id"]
    r = client.get("/api/v1/specialties", headers=_auth_header(token))
    return r.json()[0]["id"]


def _create_doctor(client, token, email=None, name="Dr. Test"):
    if email is None:
        email = f"doc-{uuid.uuid4().hex[:8]}@test.com"
    sid = _ensure_specialty(client, token)
    return client.post("/api/v1/doctors/", json={
        "email": email,
        "full_name": name,
        "password": "SecurePass123!",
        "specialty_id": sid,
        "license_number": f"MED-{uuid.uuid4().hex[:8]}",
        "bio": "Test doctor",
        "consultation_fee": "100.00",
    }, headers=_auth_header(token))


class TestDoctorList:
    def test_list_requires_auth(self, client):
        r = client.get("/api/v1/doctors/")
        assert r.status_code in (401, 403)

    def test_list_empty_initially(self, client, admin_token):
        r = client.get("/api/v1/doctors/", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_list_after_create(self, client, admin_token):
        _create_doctor(client, admin_token)
        r = client.get("/api/v1/doctors/", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert len(r.json()) >= 1

    def test_list_search_by_name(self, client, admin_token):
        _create_doctor(client, admin_token, name="Dr. Buscar")
        r = client.get("/api/v1/doctors/?q=Buscar", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert any("Buscar" in d["full_name"] for d in r.json())


class TestDoctorCreate:
    def test_create_doctor(self, client, admin_token):
        r = _create_doctor(client, admin_token)
        assert r.status_code == 201
        body = r.json()
        assert body["full_name"] == "Dr. Test"
        assert "MED-" in body["license_number"]
        assert "id" in body

    def test_create_doctor_duplicate_email(self, client, admin_token):
        _create_doctor(client, admin_token, email="dupdoc@test.com")
        r = _create_doctor(client, admin_token, email="dupdoc@test.com")
        assert r.status_code == 409

    def test_create_doctor_invalid_specialty(self, client, admin_token):
        r = client.post("/api/v1/doctors/", json={
            "email": "nospec@test.com",
            "full_name": "No Spec",
            "password": "SecurePass123!",
            "specialty_id": 99999,
            "license_number": "MED-00000",
        }, headers=_auth_header(admin_token))
        assert r.status_code == 400


class TestDoctorGet:
    def test_get_doctor(self, client, admin_token):
        create_r = _create_doctor(client, admin_token, email="getdoc@test.com")
        did = create_r.json()["id"]
        r = client.get(f"/api/v1/doctors/{did}", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert r.json()["id"] == did

    def test_get_nonexistent_doctor(self, client, admin_token):
        r = client.get("/api/v1/doctors/99999", headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestDoctorUpdate:
    def test_update_doctor(self, client, admin_token):
        create_r = _create_doctor(client, admin_token, email="upddoc@test.com")
        did = create_r.json()["id"]
        r = client.patch(f"/api/v1/doctors/{did}", json={
            "bio": "Updated bio",
            "consultation_fee": "200.00",
        }, headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert r.json()["bio"] == "Updated bio"

    def test_update_nonexistent(self, client, admin_token):
        r = client.patch("/api/v1/doctors/99999", json={"bio": "X"},
                         headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestDoctorDelete:
    def test_delete_doctor(self, client, admin_token):
        create_r = _create_doctor(client, admin_token, email="deldoc@test.com")
        did = create_r.json()["id"]
        r = client.delete(f"/api/v1/doctors/{did}", headers=_auth_header(admin_token))
        assert r.status_code == 204
        # Verify gone
        r = client.get(f"/api/v1/doctors/{did}", headers=_auth_header(admin_token))
        assert r.status_code == 404

    def test_delete_nonexistent(self, client, admin_token):
        r = client.delete("/api/v1/doctors/99999", headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestDoctorSchedules:
    def test_add_schedule(self, client, admin_token):
        doc = _create_doctor(client, admin_token, email="sched@test.com")
        did = doc.json()["id"]
        r = client.post(f"/api/v1/doctors/{did}/schedules", json={
            "weekday": 0, "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30,
        }, headers=_auth_header(admin_token))
        assert r.status_code == 201
        assert r.json()["weekday"] == 0

    def test_list_schedules(self, client, admin_token):
        doc = _create_doctor(client, admin_token, email="listsched@test.com")
        did = doc.json()["id"]
        client.post(f"/api/v1/doctors/{did}/schedules", json={
            "weekday": 1, "start_time": "08:00", "end_time": "12:00", "slot_minutes": 20,
        }, headers=_auth_header(admin_token))
        r = client.get(f"/api/v1/doctors/{did}/schedules", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert len(r.json()) >= 1

    def test_replace_schedules(self, client, admin_token):
        doc = _create_doctor(client, admin_token, email="replsched@test.com")
        did = doc.json()["id"]
        # Add initial
        client.post(f"/api/v1/doctors/{did}/schedules", json={
            "weekday": 0, "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30,
        }, headers=_auth_header(admin_token))
        # Replace all
        r = client.put(f"/api/v1/doctors/{did}/schedules", json=[
            {"weekday": 2, "start_time": "10:00", "end_time": "14:00", "slot_minutes": 45},
        ], headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert len(r.json()) == 1
        assert r.json()[0]["weekday"] == 2
