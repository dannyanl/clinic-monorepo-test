"""Governance tests for explicit network and clinic source-review grants."""
from uuid import uuid4

from app.core.security import hash_password
from app.database.database import SessionLocal
from app.models import ActivityLog, Tenant, TenantNetwork, TenantNetworkAdmin, User


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _login(client, email, password):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_superadmin_can_create_list_revoke_and_reactivate_exact_scope_grants(client, admin_token):
    suffix = uuid4().hex[:10]
    superadmin_email = f"grant-superadmin-{suffix}@example.com"
    reviewer_email = f"grant-reviewer-{suffix}@example.com"
    password = "Grant!12345"

    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Grant Network {suffix}")
        db.add(network)
        db.flush()
        reviewer = User(
            email=reviewer_email, full_name="Synthetic Network Reviewer",
            hashed_password=hash_password(password), role="admin",
            tenant_id=None, is_active=True, email_verified=True,
        )
        superadmin = User(
            email=superadmin_email, full_name="Synthetic Platform Admin",
            hashed_password=hash_password(password), role="superadmin",
            tenant_id=None, is_active=True, email_verified=True,
        )
        db.add_all([reviewer, superadmin])
        db.commit()
        network_id, reviewer_id = network.id, reviewer.id
    finally:
        db.close()

    superadmin_token = _login(client, superadmin_email, password)
    reviewer_token = _login(client, reviewer_email, password)
    base = "/api/v1/patient-record-transfers/admin/grants"

    denied = client.get(base, headers=_auth(reviewer_token))
    assert denied.status_code == 403, denied.text

    created = client.post(base, headers=_auth(superadmin_token), json={
        "user_id": reviewer_id, "network_id": network_id,
    })
    assert created.status_code == 201, created.text
    grant_id = created.json()["id"]
    assert created.json()["is_active"] is True
    assert created.json()["network_id"] == network_id

    duplicate = client.post(base, headers=_auth(superadmin_token), json={
        "user_id": reviewer_id, "network_id": network_id,
    })
    assert duplicate.status_code == 409, duplicate.text

    listed = client.get(base, headers=_auth(superadmin_token))
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1\n    assert any(row["id"] == grant_id and row["user_email"] == reviewer_email for row in listed.json()["items"])

    revoked = client.delete(f"{base}/{grant_id}", headers=_auth(superadmin_token))
    assert revoked.status_code == 204, revoked.text

    reactivated = client.post(base, headers=_auth(superadmin_token), json={
        "user_id": reviewer_id, "network_id": network_id,
    })
    assert reactivated.status_code == 201, reactivated.text
    assert reactivated.json()["id"] == grant_id
    assert reactivated.json()["is_active"] is True\n\n    db = SessionLocal()\n    try:\n        actions = [row.action for row in db.query(ActivityLog).filter(\n            ActivityLog.entity == "tenant_network_admin", ActivityLog.entity_id == grant_id\n        ).order_by(ActivityLog.id.asc()).all()]\n        assert "network_admin.grant_created" in actions\n        assert "network_admin.grant_revoked" in actions\n        assert "network_admin.grant_reactivated" in actions\n    finally:\n        db.close()


def test_network_grant_requires_exactly_one_scope_and_active_admin_user(client):
    suffix = uuid4().hex[:10]
    email = f"grant-validation-{suffix}@example.com"
    password = "Grant!12345"
    db = SessionLocal()
    try:
        actor = User(
            email=email, full_name="Synthetic Platform Admin",
            hashed_password=hash_password(password), role="superadmin",
            tenant_id=None, is_active=True, email_verified=True,
        )
        patient = User(
            email=f"grant-patient-{suffix}@example.com", full_name="Synthetic Patient",
            hashed_password=hash_password(password), role="patient",
            tenant_id=None, is_active=True, email_verified=True,
        )
        db.add_all([actor, patient])
        db.commit()
        patient_id = patient.id
    finally:
        db.close()

    token = _login(client, email, password)
    base = "/api/v1/patient-record-transfers/admin/grants"

    invalid_scope = client.post(base, headers=_auth(token), json={
        "user_id": patient_id,
    })
    assert invalid_scope.status_code == 422, invalid_scope.text

    non_admin = client.post(base, headers=_auth(token), json={
        "user_id": patient_id, "tenant_id": 1,
    })
    assert non_admin.status_code == 404, non_admin.text



def test_admin_candidate_search_and_grant_pagination_are_bounded(client):
    suffix = uuid4().hex[:10]
    email = f"searchable-admin-{suffix}@example.com"
    password = "Grant!12345"
    db = SessionLocal()
    try:
        actor = User(
            email=f"search-superadmin-{suffix}@example.com",
            full_name="Synthetic Platform Admin",
            hashed_password=hash_password(password), role="superadmin",
            tenant_id=None, is_active=True, email_verified=True,
        )
        eligible = User(
            email=email, full_name="Searchable Network Reviewer",
            hashed_password=hash_password(password), role="admin",
            tenant_id=None, is_active=True, email_verified=True,
        )
        blocked = User(
            email=f"blocked-admin-{suffix}@example.com", full_name="Blocked Reviewer",
            hashed_password=hash_password(password), role="admin",
            tenant_id=None, is_active=True, is_blocked=True, email_verified=True,
        )
        db.add_all([actor, eligible, blocked])
        db.commit()
        eligible_id = eligible.id
        actor_email = actor.email
    finally:
        db.close()

    token = _login(client, actor_email, password)
    base = "/api/v1/patient-record-transfers/admin"
    candidates = client.get(f"{base}/users", params={"search": "Searchable"}, headers=_auth(token))
    assert candidates.status_code == 200, candidates.text
    assert [item["id"] for item in candidates.json()] == [eligible_id]

    short_search = client.get(f"{base}/users", params={"search": "x"}, headers=_auth(token))
    assert short_search.status_code == 422

    page = client.get(f"{base}/grants", params={"offset": 0, "limit": 1}, headers=_auth(token))
    assert page.status_code == 200, page.text
    assert set(page.json()) == {"items", "offset", "limit", "total", "has_more"}
    assert page.json()["limit"] == 1
