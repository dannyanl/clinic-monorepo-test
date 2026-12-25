"""Exact-scope semantics for network administrator grants."""
from uuid import uuid4

from app.core.security import hash_password
from app.database.database import SessionLocal
from app.models import Tenant, TenantNetwork, TenantNetworkAdmin, User


def test_network_and_exact_clinic_grants_have_non_overlapping_scope():
    from app.api.v1.endpoints.patient_record_transfers import _is_admin

    suffix = uuid4().hex[:10]
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Scope Network {suffix}")
        db.add(network)
        db.flush()
        first = Tenant(slug=f"scope-a-{suffix}", name="Scope Clinic A", plan="starter",
                       status="active", network_id=network.id)
        second = Tenant(slug=f"scope-b-{suffix}", name="Scope Clinic B", plan="starter",
                        status="active", network_id=network.id)
        user = User(email=f"scope-user-{suffix}@example.com", full_name="Scope Reviewer",
                    hashed_password=hash_password("Scope!12345"), role="admin",
                    is_active=True, email_verified=True)
        db.add_all([first, second, user])
        db.flush()

        db.add(TenantNetworkAdmin(user_id=user.id, network_id=None,
                                  tenant_id=first.id, is_active=True))
        db.flush()
        assert _is_admin(db, user, first) is True
        assert _is_admin(db, user, second) is False

        db.query(TenantNetworkAdmin).filter_by(user_id=user.id, tenant_id=first.id).one().is_active = False
        db.add(TenantNetworkAdmin(user_id=user.id, network_id=network.id,
                                  tenant_id=None, is_active=True))
        db.flush()
        assert _is_admin(db, user, first) is True
        assert _is_admin(db, user, second) is True
    finally:
        db.rollback()
        db.close()
