"""Regression tests for explicit multi-clinic staff memberships."""
import uuid
import pytest
from fastapi import HTTPException
from app.api.v1.endpoints.tenants import MembershipCreate, create_membership, revoke_membership
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import SessionLocal
from app.models import Tenant, User


def _tenant(db):
    suffix = uuid.uuid4().hex[:12]
    obj = Tenant(slug=f"member-{suffix}", name=f"Member {suffix}", status="active")
    db.add(obj)
    db.flush()
    return obj


def _user(db, tenant_id, role):
    suffix = uuid.uuid4().hex
    obj = User(email=f"{suffix}@member.test", hashed_password="unused",
               full_name="Membership test", role=role, tenant_id=tenant_id)
    db.add(obj)
    db.flush()
    return obj


def test_membership_grants_and_revocation_removes_cross_clinic_scope():
    db = SessionLocal()
    try:
        clinic_a, clinic_b = _tenant(db), _tenant(db)
        admin = _user(db, clinic_a.id, "admin")
        doctor = _user(db, clinic_b.id, "doctor")
        db.commit()
        membership = create_membership(MembershipCreate(user_id=doctor.id), db=db, me=admin)
        assert clinic_a.id in tenant_scope_ids(doctor, db)
        revoke_membership(membership.id, db=db, me=admin)
        db.expire_all()
        assert clinic_a.id not in tenant_scope_ids(doctor, db)
    finally:
        db.close()


def test_membership_cannot_be_granted_to_admin_identity():
    db = SessionLocal()
    try:
        clinic_a, clinic_b = _tenant(db), _tenant(db)
        admin = _user(db, clinic_a.id, "admin")
        other_admin = _user(db, clinic_b.id, "admin")
        db.commit()
        with pytest.raises(HTTPException) as exc:
            create_membership(MembershipCreate(user_id=other_admin.id), db=db, me=admin)
        assert exc.value.status_code == 400
    finally:
        db.close()
