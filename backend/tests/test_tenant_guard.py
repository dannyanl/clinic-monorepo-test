"""Regression tests for clinic and clinic-network authorization boundaries."""
import uuid

import pytest
from fastapi import HTTPException

from app.core.tenant_guard import (
    assert_own_tenant,
    check_network_access,
    tenant_scope_ids,
)
from app.database.database import SessionLocal
from app.models import Tenant, TenantNetwork, User


def _suffix():
    return uuid.uuid4().hex


def _tenant(db, *, network_id=None, status="active"):
    suffix = _suffix()
    tenant = Tenant(
        slug=f"guard-{suffix[:16]}",
        name=f"Guard clinic {suffix[:8]}",
        status=status,
        network_id=network_id,
    )
    db.add(tenant)
    db.flush()
    return tenant


def _user(db, tenant_id, role):
    suffix = _suffix()
    user = User(
        email=f"{role}-{suffix}@test.local",
        hashed_password="not-used",
        full_name=f"Test {role}",
        role=role,
        tenant_id=tenant_id,
    )
    db.add(user)
    db.flush()
    return user


def test_admin_scope_requires_explicit_membership_not_network_link():
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Network {_suffix()}")
        db.add(network)
        db.flush()
        own = _tenant(db, network_id=network.id)
        peer = _tenant(db, network_id=network.id)
        suspended = _tenant(db, network_id=network.id, status="suspended")
        outside = _tenant(db)
        admin = _user(db, own.id, "admin")
        db.commit()

        scope = tenant_scope_ids(admin, db)
        assert scope == {own.id}
        from app.models import TenantMembership
        db.add(TenantMembership(tenant_id=peer.id, user_id=admin.id, role='admin', status='active'))
        db.commit()
        scope = tenant_scope_ids(admin, db)
        assert scope == {own.id}
        from app.models import TenantMembership
        db.add(TenantMembership(tenant_id=peer.id, user_id=admin.id, role='admin', status='active'))
        db.commit()
        scope = tenant_scope_ids(admin, db)
        assert scope == {own.id, peer.id}
        assert all(isinstance(item, int) for item in scope)
        assert suspended.id not in scope
        assert outside.id not in scope
    finally:
        db.close()


def test_non_admin_cannot_cross_clinic_network_boundary():
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Network {_suffix()}")
        db.add(network)
        db.flush()
        own = _tenant(db, network_id=network.id)
        peer = _tenant(db, network_id=network.id)
        doctor = _user(db, own.id, "doctor")
        receptionist = _user(db, own.id, "receptionist")
        db.commit()

        assert check_network_access(doctor, own.id, db) is True
        assert check_network_access(doctor, peer.id, db) is False
        assert check_network_access(receptionist, peer.id, db) is False
    finally:
        db.close()


def test_admin_requires_membership_to_access_peer_clinic():
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Network {_suffix()}")
        other_network = TenantNetwork(name=f"Other network {_suffix()}")
        db.add_all([network, other_network])
        db.flush()
        own = _tenant(db, network_id=network.id)
        peer = _tenant(db, network_id=network.id)
        outside = _tenant(db, network_id=other_network.id)
        admin = _user(db, own.id, "admin")
        db.commit()

        assert check_network_access(admin, peer.id, db) is False
        from app.models import TenantMembership
        db.add(TenantMembership(tenant_id=peer.id, user_id=admin.id, role='admin', status='active'))
        db.commit()
        assert check_network_access(admin, peer.id, db) is False
        from app.models import TenantMembership
        db.add(TenantMembership(tenant_id=peer.id, user_id=admin.id, role='admin', status='active'))
        db.commit()
        assert check_network_access(admin, peer.id, db) is True
        assert check_network_access(admin, outside.id, db) is False
    finally:
        db.close()


def test_records_without_tenant_are_denied():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        admin = _user(db, tenant.id, "admin")
        db.commit()
        with pytest.raises(HTTPException) as exc:
            assert_own_tenant(admin, None, db)
        assert exc.value.status_code == 403
    finally:
        db.close()


def test_network_access_denied_when_either_clinic_is_suspended():
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Network {_suffix()}")
        db.add(network)
        db.flush()
        own = _tenant(db, network_id=network.id)
        suspended_peer = _tenant(db, network_id=network.id, status="suspended")
        admin = _user(db, own.id, "admin")
        db.commit()

        assert check_network_access(admin, suspended_peer.id, db) is False
        own.status = "suspended"
        db.commit()
        assert check_network_access(admin, own.id, db) is False
    finally:
        db.close()


def test_users_without_tenant_have_no_network_access():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        unassigned = _user(db, None, "admin")
        db.commit()
        assert tenant_scope_ids(unassigned, db) == set()
        assert check_network_access(unassigned, tenant.id, db) is False
    finally:
        db.close()

def test_suspended_home_clinic_has_empty_scope_and_cannot_access_own_records():
    db = SessionLocal()
    try:
        suspended = _tenant(db, status="suspended")
        admin = _user(db, suspended.id, "admin")
        db.commit()

        assert tenant_scope_ids(admin, db) == set()
        with pytest.raises(HTTPException) as exc:
            assert_own_tenant(admin, suspended.id, db)
        assert exc.value.status_code == 403
    finally:
        db.close()

