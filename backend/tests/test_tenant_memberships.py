"""Regression tests for invitation acceptance and clinic-specific roles."""
import uuid
import pytest
from fastapi import HTTPException
from app.api.v1.endpoints.tenants import MembershipCreate, create_membership, accept_membership, revoke_membership, list_my_pending_invitations
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import SessionLocal
from app.models import Tenant, TenantMembership, User


def _tenant(db):
    suffix = uuid.uuid4().hex[:12]
    item = Tenant(slug=f"member-{suffix}", name=f"Member {suffix}", status="active")
    db.add(item); db.flush(); return item


def _user(db, tenant_id, role):
    suffix = uuid.uuid4().hex
    item = User(email=f"{suffix}@member.test", hashed_password="unused", full_name="Membership test", role=role, tenant_id=tenant_id)
    db.add(item); db.flush(); return item


def test_invitation_is_pending_until_invited_user_accepts():
    db = SessionLocal()
    try:
        a, b = _tenant(db), _tenant(db)
        admin, doctor = _user(db, a.id, "admin"), _user(db, b.id, "doctor")
        db.commit()
        invitation = create_membership(MembershipCreate(user_id=doctor.id, role="nurse"), db=db, me=admin)
        assert invitation.status == "pending"
        with pytest.raises(HTTPException):
            accept_membership(invitation.id, db=db, me=admin, tenant=a)
        accepted = accept_membership(invitation.id, db=db, me=doctor, tenant=a)
        assert accepted.status == "active"
        assert accepted.role == "nurse"
    finally:
        db.close()


def test_invitation_rejects_platform_and_admin_roles():
    db = SessionLocal()
    try:
        a, b = _tenant(db), _tenant(db)
        admin, other_admin = _user(db, a.id, "admin"), _user(db, b.id, "admin")
        db.commit()
        with pytest.raises(HTTPException) as exc:
            create_membership(MembershipCreate(user_id=other_admin.id), db=db, me=admin)
        assert exc.value.status_code == 400
    finally:
        db.close()


def test_revocation_removes_membership_access():
    db = SessionLocal()
    try:
        a, b = _tenant(db), _tenant(db)
        admin, doctor = _user(db, a.id, "admin"), _user(db, b.id, "doctor")
        db.commit()
        membership = TenantMembership(tenant_id=a.id, user_id=doctor.id, role="doctor", status="active")
        db.add(membership); db.commit(); db.refresh(membership)
        revoke_membership(membership.id, db=db, me=admin)
        db.refresh(membership)
        assert membership.status == "revoked"
    finally:
        db.close()


def test_invited_user_can_discover_pending_invitations_without_accepting_them():
    db = SessionLocal()
    try:
        clinic, home = _tenant(db), _tenant(db)
        admin, doctor = _user(db, clinic.id, "admin"), _user(db, home.id, "doctor")
        db.commit()
        invitation = create_membership(MembershipCreate(user_id=doctor.id, role="nurse"), db=db, me=admin)
        results = list_my_pending_invitations(db=db, me=doctor)
        assert len(results) == 1
        assert results[0].id == invitation.id
        assert results[0].tenant_slug == clinic.slug
        assert results[0].role == "nurse"
        assert invitation.status == "pending"
    finally:
        db.close()


def test_roles_are_effective_per_selected_clinic_and_never_persisted():
    from starlette.requests import Request
    from app.api.v1.dependencies.auth import get_current_user, get_role_permission_map
    from app.core.security import create_access_token
    from app.models import ClinicRole, RolePermission

    db = SessionLocal()
    try:
        home, clinic_a, clinic_b = _tenant(db), _tenant(db), _tenant(db)
        user = _user(db, home.id, "doctor")
        db.flush()
        db.add_all([
            TenantMembership(tenant_id=clinic_a.id, user_id=user.id, role="nurse", status="active"),
            TenantMembership(tenant_id=clinic_b.id, user_id=user.id, role="receptionist", status="active"),
        ])
        nurse_role = ClinicRole(tenant_id=clinic_a.id, name="Nurse policy", role_key="nurse", is_active=True)
        db.add(nurse_role)
        db.flush()
        db.add(RolePermission(role_id=nurse_role.id, resource="patients", can_read=True))
        db.commit()
        token = create_access_token(user.id, "doctor", home.id, user.token_version)

        def request_for(path):
            return Request({"type": "http", "method": "GET", "path": path,
                            "headers": [], "query_string": b"", "server": ("test", 80),
                            "scheme": "http"})

        effective_a = get_current_user(request_for("/api/v1/patients"), token, db, clinic_a)
        assert effective_a.role == "nurse"
        assert effective_a.tenant_id == clinic_a.id
        assert tenant_scope_ids(effective_a, db) == {clinic_a.id}
        assert get_role_permission_map(effective_a, db)["patients"]["can_read"] is True
        db.flush()
        db.expire(effective_a)
        stored = db.get(User, user.id)
        assert stored.tenant_id == home.id
        assert stored.role == "doctor"

        effective_b = get_current_user(request_for("/api/v1/patients"), token, db, clinic_b)
        assert effective_b.role == "receptionist"
        assert effective_b.tenant_id == clinic_b.id
        assert tenant_scope_ids(effective_b, db) == {clinic_b.id}
        db.flush()
        db.expire(effective_b)
        stored = db.get(User, user.id)
        assert stored.tenant_id == home.id
        assert stored.role == "doctor"
    finally:
        db.close()
