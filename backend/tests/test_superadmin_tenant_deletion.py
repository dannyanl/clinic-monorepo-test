import uuid

from app.core.security import create_access_token, hash_password
from app.database.database import SessionLocal
from app.models import ActivityLog, Tenant, User


def _clinic_and_admin():
    db = SessionLocal()
    suffix = uuid.uuid4().hex[:12]
    tenant = Tenant(slug=f"delete-{suffix}", name="Deletion test clinic", status="active")
    db.add(tenant)
    db.flush()
    admin = User(
        email=f"delete-admin-{suffix}@clinic.app",
        full_name="Clinic Admin",
        hashed_password=hash_password("ClinicAdmin123!"),
        role="admin",
        tenant_id=tenant.id,
        is_active=True,
        email_verified=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(tenant)
    db.refresh(admin)
    tenant_id, admin_id = tenant.id, admin.id
    db.close()
    return tenant_id, admin_id


def _token_for(user_id, role, tenant_id=None):
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        return create_access_token(
            user.id, role, tenant_id, token_version=user.token_version
        )
    finally:
        db.close()


def _superadmin_token():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.role == "superadmin").first()
        assert user is not None
        return create_access_token(
            user.id, user.role, user.tenant_id, token_version=user.token_version
        )
    finally:
        db.close()


def test_delete_tenant_archives_without_deleting_clinic_or_users(client):
    tenant_id, admin_id = _clinic_and_admin()
    headers = {"Authorization": f"Bearer {_superadmin_token()}"}

    response = client.delete(
        f"/api/v1/superadmin/tenants/{tenant_id}?reason=Customer%20requested%20closure",
        headers=headers,
    )
    assert response.status_code == 204, response.text

    db = SessionLocal()
    try:
        tenant = db.get(Tenant, tenant_id)
        admin = db.get(User, admin_id)
        assert tenant is not None
        assert tenant.status == "deletion_pending"
        assert tenant.deletion_requested_at is not None
        assert tenant.deletion_requested_by_id is not None
        assert tenant.deletion_reason == "Customer requested closure"
        assert admin is not None
        assert admin.tenant_id == tenant_id
    finally:
        db.close()


def test_deletion_pending_clinic_blocks_existing_user_tokens_and_can_be_restored(client):
    tenant_id, admin_id = _clinic_and_admin()
    admin_headers = {
        "Authorization": f"Bearer {_token_for(admin_id, 'admin', tenant_id)}"
    }
    superadmin_headers = {"Authorization": f"Bearer {_superadmin_token()}"}

    deleted = client.delete(
        f"/api/v1/superadmin/tenants/{tenant_id}", headers=superadmin_headers
    )
    assert deleted.status_code == 204, deleted.text

    blocked = client.get("/api/v1/auth/me", headers=admin_headers)
    # Tenant deletion increments token_version, invalidating existing access tokens.
    assert blocked.status_code == 401, blocked.text

    db = SessionLocal()
    try:
        email = db.get(User, admin_id).email
    finally:
        db.close()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "ClinicAdmin123!"})
    assert login.status_code == 403, login.text

    restored = client.post(
        f"/api/v1/superadmin/tenants/{tenant_id}/restore",
        headers=superadmin_headers,
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["status"] == "active"
    assert restored.json()["deletion_requested_at"] is None

    # Restoration re-enables the tenant but never revives previously revoked tokens.
    still_blocked = client.get("/api/v1/auth/me", headers=admin_headers)
    assert still_blocked.status_code == 401, still_blocked.text

    fresh_login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "ClinicAdmin123!"},
    )
    assert fresh_login.status_code == 200, fresh_login.text
    fresh_headers = {
        "Authorization": f"Bearer {fresh_login.json()['access_token']}"
    }
    allowed = client.get("/api/v1/auth/me", headers=fresh_headers)
    assert allowed.status_code == 200, allowed.text

    db = SessionLocal()
    try:
        events = db.query(ActivityLog).filter(
            ActivityLog.entity == "tenant", ActivityLog.entity_id == tenant_id
        ).order_by(ActivityLog.id).all()
        assert [event.action for event in events] == [
            "tenant.deletion_requested", "tenant.restored"
        ]
    finally:
        db.close()


def test_regular_clinic_admin_cannot_request_tenant_deletion(client):
    tenant_id, admin_id = _clinic_and_admin()
    headers = {
        "Authorization": f"Bearer {_token_for(admin_id, 'admin', tenant_id)}"
    }
    response = client.delete(
        f"/api/v1/superadmin/tenants/{tenant_id}", headers=headers
    )
    assert response.status_code == 403, response.text


def test_deletion_request_is_idempotency_protected(client):
    tenant_id, _ = _clinic_and_admin()
    headers = {"Authorization": f"Bearer {_superadmin_token()}"}
    first = client.delete(
        f"/api/v1/superadmin/tenants/{tenant_id}", headers=headers
    )
    second = client.delete(
        f"/api/v1/superadmin/tenants/{tenant_id}", headers=headers
    )
    assert first.status_code == 204, first.text
    assert second.status_code == 409, second.text
