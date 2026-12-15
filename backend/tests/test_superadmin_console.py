from uuid import uuid4

from app.core.security import create_access_token, hash_password
from app.database.database import SessionLocal
from app.models import ActivityLog, Tenant, User


def _superadmin_headers():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.role == "superadmin").first()
        assert user is not None
        token = create_access_token(user.id, user.role, user.tenant_id, token_version=user.token_version)
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def _make_user(role="doctor", tenant_id=None):
    suffix = uuid4().hex[:12]
    return User(
        email=f"console-{suffix}@example.com",
        full_name="Console Test User",
        hashed_password=hash_password("ConsoleTestPassword123!"),
        role=role, tenant_id=tenant_id, is_active=True, email_verified=True,
    )


def test_superadmin_console_endpoints_are_restricted(client):
    db = SessionLocal()
    try:
        tenant = Tenant(slug=f"console-{uuid4().hex[:10]}", name="Console Clinic", status="active")
        db.add(tenant)
        db.flush()
        admin = _make_user("admin", tenant.id)
        db.add(admin)
        db.commit()
        admin_email = admin.email
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": admin_email, "password": "ConsoleTestPassword123!",
    })
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    for path in ("/users", "/audit", "/operations/overview"):
        response = client.get(f"/api/v1/superadmin{path}", headers=headers)
        assert response.status_code == 403, (path, response.text)


def test_global_user_search_never_exposes_superadmin_or_credentials(client):
    db = SessionLocal()
    try:
        tenant = Tenant(slug=f"console-{uuid4().hex[:10]}", name="Search Clinic", status="active")
        db.add(tenant)
        db.flush()
        user = _make_user("doctor", tenant.id)
        db.add(user)
        db.commit()
        email = user.email
    finally:
        db.close()

    response = client.get("/api/v1/superadmin/users?q=Console%20Test", headers=_superadmin_headers())
    assert response.status_code == 200, response.text
    payload = response.json()
    assert any(item["email"] == email for item in payload["items"])
    assert all(item["role"] != "superadmin" for item in payload["items"])
    assert "hashed_password" not in str(payload)
    assert "token_version" not in str(payload)


def test_global_user_block_revokes_sessions_and_creates_audit_event(client):
    db = SessionLocal()
    try:
        tenant = Tenant(slug=f"console-{uuid4().hex[:10]}", name="Status Clinic", status="active")
        db.add(tenant)
        db.flush()
        user = _make_user("doctor", tenant.id)
        db.add(user)
        db.commit()
        user_id = user.id
        user_token = create_access_token(user.id, user.role, user.tenant_id, token_version=user.token_version)
    finally:
        db.close()

    response = client.patch(
        f"/api/v1/superadmin/users/{user_id}/status",
        headers=_superadmin_headers(),
        json={"is_active": False, "is_blocked": True},
    )
    assert response.status_code == 200, response.text
    blocked = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {user_token}"})
    assert blocked.status_code == 401, blocked.text

    db = SessionLocal()
    try:
        event = db.query(ActivityLog).filter(
            ActivityLog.action == "user.global_status_updated",
            ActivityLog.entity_id == user_id,
        ).first()
        assert event is not None
    finally:
        db.close()


def test_superadmin_cannot_change_own_status(client):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.role == "superadmin").first()
        assert user is not None
        user_id = user.id
    finally:
        db.close()
    response = client.patch(
        f"/api/v1/superadmin/users/{user_id}/status",
        headers=_superadmin_headers(),
        json={"is_active": False, "is_blocked": True},
    )
    assert response.status_code == 409, response.text


def test_global_audit_and_operations_overview_return_platform_metadata_only(client):
    headers = _superadmin_headers()
    audit = client.get("/api/v1/superadmin/audit?entity=tenant", headers=headers)
    assert audit.status_code == 200, audit.text
    assert "hashed_password" not in str(audit.json())
    operations = client.get("/api/v1/superadmin/operations/overview", headers=headers)
    assert operations.status_code == 200, operations.text
    assert "clinics_total" in operations.json()
    assert "users_locked" in operations.json()



def test_superadmin_can_manage_plan_catalog_and_changes_are_audited(client):
    headers = _superadmin_headers()
    suffix = uuid4().hex[:10]
    created = client.post("/api/v1/billing/admin/plans", headers=headers, json={
        "code": f"console-{suffix}", "name": "Console Plan", "description": "Admin-created plan",
        "currency": "eur", "monthly_price_cents": 2500, "yearly_price_cents": 25000,
        "max_staff": 5, "max_doctors": 2, "max_patients": 100,
        "max_appointments_month": 500, "features": ["reports"], "is_active": True,
    })
    assert created.status_code == 201, created.text
    plan = created.json()
    assert plan["currency"] == "EUR"
    updated = client.patch(
        f"/api/v1/billing/admin/plans/{plan['id']}", headers=headers,
        json={"monthly_price_cents": 3000, "is_active": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["monthly_price_cents"] == 3000
    assert updated.json()["is_active"] is False

    db = SessionLocal()
    try:
        actions = db.query(ActivityLog.action).filter(
            ActivityLog.entity == "saas_plan", ActivityLog.entity_id == plan["id"]
        ).order_by(ActivityLog.id).all()
        assert [row[0] for row in actions] == ["saas_plan.created", "saas_plan.updated"]
    finally:
        db.close()



def test_support_inbox_and_platform_settings_are_superadmin_controlled(client, admin_token):
    created = client.post(
        "/api/v1/support/tickets",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "subject": "Need help configuring clinic",
            "description": "The clinic needs help with initial configuration.",
            "category": "technical",
        },
    )
    assert created.status_code == 201, created.text
    ticket_id = created.json()["id"]
    mine = client.get("/api/v1/support/tickets/mine", headers={"Authorization": f"Bearer {admin_token}"})
    assert mine.status_code == 200, mine.text
    assert any(ticket["id"] == ticket_id for ticket in mine.json())

    headers = _superadmin_headers()
    inbox = client.get("/api/v1/superadmin/support/tickets?status=open", headers=headers)
    assert inbox.status_code == 200, inbox.text
    assert any(ticket["id"] == ticket_id for ticket in inbox.json()["items"])

    updated = client.patch(
        f"/api/v1/superadmin/support/tickets/{ticket_id}",
        headers=headers,
        json={"status": "in_progress", "priority": "high", "message": "We are reviewing your request."},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["priority"] == "high"
    assert updated.json()["messages"][-1]["message"] == "We are reviewing your request."

    saved = client.patch(
        "/api/v1/superadmin/settings",
        headers=headers,
        json={
            "public_registration_enabled": False,
            "announcement_enabled": True,
            "announcement_message": "Scheduled maintenance this weekend.",
            "default_language": "es",
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["public_registration_enabled"] is False
    assert saved.json()["announcement_enabled"] is True
    assert saved.json()["default_language"] == "es"

    registration = client.post("/api/v1/auth/register", json={
        "email": f"disabled-{uuid4().hex}@clinic.app",
        "password": "StrongPassword123!",
        "full_name": "Registration Disabled",
    })
    assert registration.status_code == 403, registration.text
    restored = client.patch(
        "/api/v1/superadmin/settings", headers=headers,
        json={"public_registration_enabled": True},
    )
    assert restored.status_code == 200, restored.text


def test_support_inbox_and_platform_settings_are_not_public(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    inbox = client.get("/api/v1/superadmin/support/tickets", headers=headers)
    settings = client.get("/api/v1/superadmin/settings", headers=headers)
    assert inbox.status_code == 403
    assert settings.status_code == 403
