"""Tests for patients CRUD endpoints."""
import uuid


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _ensure_specialty(client, token):
    """Create a specialty if it doesn't exist yet."""
    r = client.get("/api/v1/specialties", headers=_auth_header(token))
    if r.status_code == 200 and len(r.json()) > 0:
        return r.json()[0]["id"]
    r = client.post("/api/v1/specialties", json={"name": "Medicina General"},
                     headers=_auth_header(token))
    if r.status_code in (200, 201):
        return r.json()["id"]
    # If 409 or similar, re-list
    r = client.get("/api/v1/specialties", headers=_auth_header(token))
    return r.json()[0]["id"]


def _create_patient(client, token, email=None, name="Paciente Test"):
    if email is None:
        email = f"patient-{uuid.uuid4().hex[:8]}@test.com"
    return client.post("/api/v1/patients/", json={
        "email": email,
        "full_name": name,
        "password": "SecurePass123!",
        "dni": f"DNI{uuid.uuid4().hex[:6]}",
        "phone": "+541112345678",
    }, headers=_auth_header(token))


class TestPatientList:
    def test_list_requires_auth(self, client):
        r = client.get("/api/v1/patients/")
        assert r.status_code in (401, 403)

    def test_list_empty_initially(self, client, admin_token):
        r = client.get("/api/v1/patients/", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_list_after_create(self, client, admin_token):
        _create_patient(client, admin_token)
        r = client.get("/api/v1/patients/", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert len(r.json()) >= 1


class TestPatientCreate:
    def test_create_patient(self, client, admin_token):
        r = _create_patient(client, admin_token)
        assert r.status_code == 201
        body = r.json()
        assert body["full_name"] == "Paciente Test"
        assert "test.com" in body["email"]
        assert "DNI" in body["dni"]
        assert "id" in body

    def test_create_patient_duplicate_email(self, client, admin_token):
        _create_patient(client, admin_token, email="dup@test.com")
        r = _create_patient(client, admin_token, email="dup@test.com")
        assert r.status_code == 409

    def test_create_patient_invalid_email(self, client, admin_token):
        r = client.post("/api/v1/patients/", json={
            "email": "not-an-email",
            "full_name": "Bad",
            "password": "SecurePass123!",
        }, headers=_auth_header(admin_token))
        assert r.status_code in (400, 422)

    def test_create_patient_short_password(self, client, admin_token):
        r = client.post("/api/v1/patients/", json={
            "email": "short@test.com",
            "full_name": "Short",
            "password": "123",
        }, headers=_auth_header(admin_token))
        assert r.status_code in (400, 422)


class TestPatientGet:
    def test_get_patient(self, client, admin_token):
        create_r = _create_patient(client, admin_token, email="get@test.com")
        pid = create_r.json()["id"]
        r = client.get(f"/api/v1/patients/{pid}", headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert r.json()["id"] == pid

    def test_get_nonexistent_patient(self, client, admin_token):
        r = client.get("/api/v1/patients/99999", headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestPatientUpdate:
    def test_update_patient(self, client, admin_token):
        create_r = _create_patient(client, admin_token, email="upd@test.com")
        pid = create_r.json()["id"]
        r = client.patch(f"/api/v1/patients/{pid}", json={
            "full_name": "Nombre Actualizado",
            "phone": "+5499999999",
        }, headers=_auth_header(admin_token))
        assert r.status_code == 200
        assert r.json()["full_name"] == "Nombre Actualizado"
        assert r.json()["phone"] == "+5499999999"

    def test_update_nonexistent(self, client, admin_token):
        r = client.patch("/api/v1/patients/99999", json={"full_name": "X"},
                         headers=_auth_header(admin_token))
        assert r.status_code == 404

    def test_patient_cannot_edit_clinical_fields(self, client, admin_token):
        email = f"self-{uuid.uuid4().hex[:8]}@test.com"
        created = _create_patient(client, admin_token, email=email)
        assert created.status_code == 201, created.text
        login = client.post("/api/v1/auth/login", json={
            "email": email, "password": "SecurePass123!",
        })
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        r = client.patch(
            f"/api/v1/patients/{created.json()['id']}",
            json={"allergies": "Penicillin", "blood_type": "O+"},
            headers=_auth_header(token),
        )
        assert r.status_code == 403, r.text


class TestPatientDelete:
    def test_soft_delete(self, client, admin_token):
        create_r = _create_patient(client, admin_token, email="del@test.com")
        pid = create_r.json()["id"]
        r = client.delete(f"/api/v1/patients/{pid}", headers=_auth_header(admin_token))
        assert r.status_code == 204
        # Patient should no longer appear in list
        list_r = client.get("/api/v1/patients/", headers=_auth_header(admin_token))
        ids = [p["id"] for p in list_r.json()]
        assert pid not in ids

    def test_delete_nonexistent(self, client, admin_token):
        r = client.delete("/api/v1/patients/99999", headers=_auth_header(admin_token))
        assert r.status_code == 404


class TestPatientPHIAudit:
    def test_patient_creation_writes_phi_access_event(self, client, admin_token):
        from app.database.database import SessionLocal
        from app.models import PHIAccessLog

        created = _create_patient(client, admin_token)
        assert created.status_code == 201, created.text
        patient_id = created.json()["id"]

        db = SessionLocal()
        try:
            event = db.query(PHIAccessLog).filter(
                PHIAccessLog.patient_id == patient_id,
                PHIAccessLog.resource == "patient",
                PHIAccessLog.resource_id == patient_id,
                PHIAccessLog.action == "create",
            ).first()
            assert event is not None
        finally:
            db.close()
