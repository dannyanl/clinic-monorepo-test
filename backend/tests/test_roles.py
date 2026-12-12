"""Tests for the unified role model: custom roles, base-role overrides and
granular-overrides-allowlist authorisation semantics."""

from types import SimpleNamespace

from app.api.v1.dependencies.auth import get_role_permission_map


def _login(client, email, password):
    r = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def _create_staff(client, admin_token, **overrides):
    payload = {
        "email": overrides["email"],
        "full_name": overrides.get("full_name", "Personal Prueba"),
        "password": "Contrasena!123",
    }
    if overrides.get("role"):
        payload["role"] = overrides["role"]
    if overrides.get("clinic_role_id"):
        payload["clinic_role_id"] = overrides["clinic_role_id"]
    r = client.post("/api/v1/staff", json=payload, headers=_auth_headers(admin_token))
    assert r.status_code == 201, r.text
    return r.json()


def _create_role(client, admin_token, name, permissions, role_key=None):
    payload = {"name": name, "permissions": permissions}
    if role_key:
        payload["role_key"] = role_key
    r = client.post("/api/v1/clinic-roles", json=payload, headers=_auth_headers(admin_token))
    assert r.status_code == 201, r.text
    return r.json()


ROLE_WITH_REPORTS = [
    {"resource": "reports", "can_read": True, "can_write": True, "can_delete": True, "can_export": True},
]
ROLE_NO_REPORTS = [
    {"resource": "inventory", "can_read": True, "can_write": True, "can_delete": False, "can_export": False},
]


class TestCustomRoles:
    def test_staff_with_custom_role_only_defaults_base_role(self, client, admin_token):
        role = _create_role(client, admin_token, "Auditor", ROLE_WITH_REPORTS)
        member = _create_staff(client, admin_token, email="auditor@test.app", clinic_role_id=role["id"])
        assert member["role"] == "receptionist"
        assert member["clinic_role_id"] == role["id"]

    def test_me_reports_assigned_role_name(self, client, admin_token):
        role = _create_role(client, admin_token, "Auditor", ROLE_WITH_REPORTS)
        _create_staff(client, admin_token, email="auditor-me@test.app", clinic_role_id=role["id"])
        token = _login(client, "auditor-me@test.app", "Contrasena!123")
        me = client.get("/api/v1/auth/me", headers=_auth_headers(token))
        assert me.status_code == 200
        assert me.json()["clinic_role_id"] == role["id"]
        assert me.json()["clinic_role_name"] == "Auditor"

    def test_custom_role_governs_access_by_granular_perms(self, client, admin_token):
        role = _create_role(client, admin_token, "Con reportes", ROLE_WITH_REPORTS)
        _create_staff(client, admin_token, email="reports-ok@test.app", clinic_role_id=role["id"])
        token = _login(client, "reports-ok@test.app", "Contrasena!123")
        me = client.get("/api/v1/auth/me", headers=_auth_headers(token))
        assert me.status_code == 200, me.text
        assert any(p["resource"] == "reports" and p["can_read"] for p in me.json()["permissions"])
        r = client.get("/api/v1/reports/dashboard", headers=_auth_headers(token))
        assert r.status_code == 200, r.text

    def test_custom_role_without_resource_blocked(self, client, admin_token):
        role = _create_role(client, admin_token, "Sin reportes", ROLE_NO_REPORTS)
        _create_staff(client, admin_token, email="reports-no@test.app", clinic_role_id=role["id"])
        token = _login(client, "reports-no@test.app", "Contrasena!123")
        r = client.get("/api/v1/reports/dashboard", headers=_auth_headers(token))
        assert r.status_code == 403, r.text

    def test_admin_role_cannot_be_customised(self, client, admin_token):
        r = client.post("/api/v1/clinic-roles", json={
            "name": "Admin", "role_key": "admin", "permissions": ROLE_WITH_REPORTS,
        }, headers=_auth_headers(admin_token))
        assert r.status_code == 400


class TestBaseRoleOverrides:
    def test_nurse_override_grants_access_beyond_base_allowlist(self, client, admin_token):
        override = _create_role(client, admin_token, "Enfermero/a", ROLE_WITH_REPORTS, role_key="nurse")
        assert override["role_key"] == "nurse"
        member = _create_staff(client, admin_token, email="nurse-override@test.app", role="nurse")
        assert member["clinic_role_id"] is None
        token = _login(client, "nurse-override@test.app", "Contrasena!123")
        me = client.get("/api/v1/auth/me", headers=_auth_headers(token))
        assert me.status_code == 200
        assert any(p["resource"] == "reports" and p["can_read"] for p in me.json()["permissions"])
        r = client.get("/api/v1/reports/dashboard", headers=_auth_headers(token))
        assert r.status_code == 200, r.text

    def test_overridden_system_role_present_in_list_and_upserts(self, client, admin_token):
        _create_role(client, admin_token, "Enfermero/a", ROLE_WITH_REPORTS, role_key="nurse")
        roles = client.get("/api/v1/clinic-roles", headers=_auth_headers(admin_token))
        assert roles.status_code == 200
        nurses = [r for r in roles.json() if r.get("role_key") == "nurse"]
        assert len(nurses) == 1

        # Re-saving upserts (idempotent) instead of creating a duplicate.
        r = client.post("/api/v1/clinic-roles", json={
            "name": "Enfermero/a", "role_key": "nurse", "permissions": ROLE_WITH_REPORTS,
        }, headers=_auth_headers(admin_token))
        assert r.status_code == 201
        roles2 = client.get("/api/v1/clinic-roles", headers=_auth_headers(admin_token))
        assert len([x for x in roles2.json() if x.get("role_key") == "nurse"]) == 1

    def test_system_override_keeps_locked_name(self, client, admin_token):
        override = _create_role(client, admin_token, "Enfermero/a", ROLE_WITH_REPORTS, role_key="nurse")
        r = client.patch(f"/api/v1/clinic-roles/{override['id']}", json={
            "name": "Otro nombre", "permissions": ROLE_WITH_REPORTS,
        }, headers=_auth_headers(admin_token))
        assert r.status_code == 200, r.text
        assert r.json()["name"] == "Enfermero/a"

    def test_no_override_keeps_legacy_base_allowlist(self, client, admin_token):
        # pharmacist has no override created anywhere in the suite, unlike nurse.
        _create_staff(client, admin_token, email="pharmacist-default@test.app", role="pharmacist")
        token = _login(client, "pharmacist-default@test.app", "Contrasena!123")
        me = client.get("/api/v1/auth/me", headers=_auth_headers(token))
        assert me.status_code == 200
        assert me.json()["permissions"] == []
        # Pharmacist base role is not in the dashboard allowlist -> 403 without override.
        r = client.get("/api/v1/reports/dashboard", headers=_auth_headers(token))
        assert r.status_code == 403, r.text


class TestRoleIsolation:
    def test_tenant_admin_cannot_promote_user_to_admin(self, client, admin_token):
        member = _create_staff(client, admin_token, email="promotion-target@test.app")
        r = client.patch(
            f"/api/v1/users/{member['id']}",
            json={"role": "admin"},
            headers=_auth_headers(admin_token),
        )
        assert r.status_code == 403, r.text

    def test_assigned_role_from_another_tenant_is_ignored(self):
        permission = SimpleNamespace(
            resource="reports", can_read=True, can_write=True,
            can_delete=True, can_export=True,
        )
        foreign_role = SimpleNamespace(
            tenant_id=99, is_active=True, permissions=[permission],
        )

        class FakeDB:
            def get(self, model, role_id):
                return foreign_role

        user = SimpleNamespace(
            clinic_role_id=7, tenant_id=1, role="doctor",
        )
        assert get_role_permission_map(user, FakeDB()) == {}

    def test_patient_cannot_receive_staff_permission_override(self):
        permission = SimpleNamespace(
            resource="reports", can_read=True, can_write=True,
            can_delete=True, can_export=True,
        )
        assigned_role = SimpleNamespace(
            tenant_id=1, is_active=True, permissions=[permission],
        )

        class FakeDB:
            def get(self, model, role_id):
                return assigned_role

        patient = SimpleNamespace(
            clinic_role_id=7, tenant_id=1, role="patient",
        )
        assert get_role_permission_map(patient, FakeDB()) == {}

    def test_admin_uses_system_permissions_not_custom_staff_override(self):
        permission = SimpleNamespace(
            resource="admin", can_read=True, can_write=True,
            can_delete=True, can_export=True,
        )
        assigned_role = SimpleNamespace(
            tenant_id=1, is_active=True, permissions=[permission],
        )

        class FakeDB:
            def get(self, model, role_id):
                return assigned_role

        admin = SimpleNamespace(
            clinic_role_id=7, tenant_id=1, role="admin",
        )
        assert get_role_permission_map(admin, FakeDB()) == {}

    def test_last_active_admin_cannot_disable_themselves(self, client, admin_token):
        users = client.get("/api/v1/users/", headers=_auth_headers(admin_token))
        assert users.status_code == 200, users.text
        admin = next(user for user in users.json() if user["role"] == "admin")
        response = client.patch(
            f"/api/v1/users/{admin['id']}",
            json={"is_active": False},
            headers=_auth_headers(admin_token),
        )
        assert response.status_code == 409, response.text



def test_receptionist_without_patient_export_permission_cannot_export_patient_csv(client):
    from uuid import uuid4
    from app.core.security import hash_password
    from app.database.database import SessionLocal
    from app.models import Tenant, User

    suffix = uuid4().hex[:10]
    db = SessionLocal()
    try:
        tenant = Tenant(
            slug=f"export-guard-{suffix}", name="Export Guard Clinic", status="active"
        )
        db.add(tenant)
        db.flush()
        receptionist = User(
            email=f"receptionist-export-{suffix}@example.com",
            full_name="Receptionist Export Guard",
            hashed_password=hash_password("SecurePass123!"),
            role="receptionist",
            tenant_id=tenant.id,
            is_active=True,
        )
        db.add(receptionist)
        db.commit()
        email = receptionist.email
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    response = client.get(
        "/api/v1/export/patients.csv",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 403, response.text



def test_staff_endpoint_cannot_create_or_promote_clinic_admin(client, admin_token):
    create = client.post(
        "/api/v1/staff",
        headers=_auth_headers(admin_token),
        json={
            "email": "staff-admin-escalation@example.com",
            "full_name": "Forbidden Clinic Admin",
            "password": "StrongPass123!",
            "role": "admin",
        },
    )
    assert create.status_code == 422, create.text

    staff = _create_staff(
        client, admin_token, email="staff-promotion@example.com", role="nurse"
    )
    promote = client.patch(
        f"/api/v1/staff/{staff['id']}",
        headers=_auth_headers(admin_token),
        json={"role": "admin"},
    )
    assert promote.status_code == 422, promote.text



def test_changing_custom_clinic_role_invalidates_existing_sessions(client, admin_token):
    first_role = _create_role(client, admin_token, "Role inicial", ROLE_NO_REPORTS)
    second_role = _create_role(client, admin_token, "Role actualizado", ROLE_WITH_REPORTS)
    member = _create_staff(
        client, admin_token,
        email="clinic-role-session-revocation@test.app",
        clinic_role_id=first_role["id"],
    )
    login = client.post("/api/v1/auth/login", json={
        "email": member["email"], "password": "Contrasena!123",
    })
    assert login.status_code == 200, login.text
    access = login.json()["access_token"]
    refresh = login.json()["refresh_token"]

    changed = client.patch(
        f"/api/v1/users/{member['id']}",
        json={"clinic_role_id": second_role["id"]},
        headers=_auth_headers(admin_token),
    )
    assert changed.status_code == 200, changed.text

    stale_access = client.get(
        "/api/v1/auth/me", headers=_auth_headers(access)
    )
    assert stale_access.status_code == 401
    stale_refresh = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh}
    )
    assert stale_refresh.status_code == 401
