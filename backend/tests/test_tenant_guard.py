"""Regression tests for tenant membership isolation and authorization."""
import uuid
import pytest
from fastapi import HTTPException
from app.core.tenant_guard import assert_own_tenant, check_network_access, tenant_scope_ids
from app.database.database import SessionLocal
from app.models import Tenant, TenantMembership, TenantNetwork, User


def _tenant(db, network_id=None, status="active"):
    suffix = uuid.uuid4().hex[:12]
    item = Tenant(slug=f"guard-{suffix}", name=f"Guard {suffix}", status=status, network_id=network_id)
    db.add(item); db.flush(); return item


def _user(db, tenant_id, role):
    suffix = uuid.uuid4().hex
    item = User(email=f"{suffix}@test.local", hashed_password="unused", full_name="Test", role=role, tenant_id=tenant_id)
    db.add(item); db.flush(); return item


def test_scope_contains_only_current_tenant_not_all_memberships():
    db = SessionLocal()
    try:
        own, clinic_a, clinic_b = _tenant(db), _tenant(db), _tenant(db)
        user = _user(db, own.id, "doctor")
        db.add_all([
            TenantMembership(tenant_id=clinic_a.id, user_id=user.id, role="nurse", status="active"),
            TenantMembership(tenant_id=clinic_b.id, user_id=user.id, role="receptionist", status="active"),
        ])
        db.commit()
        assert tenant_scope_ids(user, db) == {own.id}
        user.tenant_id = clinic_a.id
        user.role = "nurse"
        assert tenant_scope_ids(user, db) == {clinic_a.id}
    finally:
        db.close()


def test_network_link_does_not_grant_phi_without_membership():
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Network {uuid.uuid4().hex}")
        db.add(network); db.flush()
        own, peer = _tenant(db, network.id), _tenant(db, network.id)
        user = _user(db, own.id, "doctor")
        db.commit()
        assert check_network_access(user, peer.id, db) is False
        db.add(TenantMembership(tenant_id=peer.id, user_id=user.id, role="nurse", status="active"))
        db.commit()
        assert check_network_access(user, peer.id, db) is True
    finally:
        db.close()


def test_suspended_tenant_has_no_scope():
    db = SessionLocal()
    try:
        tenant = _tenant(db, status="suspended")
        user = _user(db, tenant.id, "doctor")
        db.commit()
        assert tenant_scope_ids(user, db) == set()
    finally:
        db.close()


def test_phi_without_tenant_is_denied():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        user = _user(db, tenant.id, "doctor")
        db.commit()
        with pytest.raises(HTTPException):
            assert_own_tenant(user, None, db)
    finally:
        db.close()
