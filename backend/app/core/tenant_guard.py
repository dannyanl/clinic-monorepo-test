"""Tenant isolation utilities: only the active request tenant is in scope."""
from fastapi import HTTPException, status
from sqlalchemy import false as sa_false

PHI_MSG = "Superadmin cannot access clinic confidential data (PHI)"


def block_superadmin_phi(user) -> None:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    if user.role == "superadmin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)


def tenant_scope_ids(user, db) -> set[int]:
    """Return only the tenant selected for this request, never every membership."""
    if not user or not getattr(user, "tenant_id", None):
        return set()
    if db is None:
        return {user.tenant_id}
    from app.models import Tenant
    tenant = db.get(Tenant, user.tenant_id)
    if not tenant or tenant.status != "active":
        return set()
    return {user.tenant_id}


def assert_own_tenant(user, obj_tenant_id: int | None, db) -> None:
    if user.role == "superadmin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)
    if obj_tenant_id is None or obj_tenant_id not in tenant_scope_ids(user, db):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access denied: wrong clinic")


def scoped(query, model, user, db=None, *, allow_superadmin: bool = False):
    if user.role == "superadmin":
        if allow_superadmin:
            return query
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)
    ids = tenant_scope_ids(user, db)
    return query.filter(model.tenant_id.in_(ids)) if ids else query.filter(sa_false())


def scoped_via_user(query, user_model, user, db=None, *, allow_superadmin: bool = False):
    if user.role == "superadmin":
        if allow_superadmin:
            return query
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)
    ids = tenant_scope_ids(user, db)
    return query.filter(user_model.tenant_id.in_(ids)) if ids else query.filter(sa_false())


def check_network_access(user, target_tenant_id: int, db) -> bool:
    """Network grouping never grants PHI; cross-tenant access needs an active membership."""
    if not user or user.role == "superadmin" or not user.tenant_id or not target_tenant_id:
        return False
    from app.models import Tenant, TenantMembership
    home = db.get(Tenant, user.tenant_id)
    target = db.get(Tenant, target_tenant_id)
    if not home or not target or home.status != "active" or target.status != "active":
        return False
    if user.tenant_id == target_tenant_id:
        return True
    return db.query(TenantMembership.id).filter(
        TenantMembership.user_id == user.id,
        TenantMembership.tenant_id == target_tenant_id,
        TenantMembership.status == "active",
    ).first() is not None


def assert_location_tenant(db, location_id: int | None, tenant_id: int | None) -> None:
    if location_id is None:
        return
    if tenant_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Resource has no owning clinic")
    from app.models import Location
    if not db.query(Location.id).filter(Location.id == location_id, Location.tenant_id == tenant_id).first():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Location does not belong to this clinic")
