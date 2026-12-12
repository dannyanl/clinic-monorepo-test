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
