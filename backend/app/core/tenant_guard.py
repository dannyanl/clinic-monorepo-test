"""
Tenant isolation utilities.

Rules:
- Every non-superadmin user is scoped to their tenant_id.
- Superadmin can view AGGREGATE / PLATFORM data only — never PHI.
- Cross-tenant access is always a 403.
"""
from fastapi import HTTPException, status
from sqlalchemy import false as sa_false

PHI_MSG = "Superadmin cannot access clinic confidential data (PHI)"


def block_superadmin_phi(user) -> None:
    """Call at the top of any PHI endpoint to block superadmin."""
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    if user.role == "superadmin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)


def assert_own_tenant(user, obj_tenant_id: int | None, db) -> None:
    """
    Raise 403 if the requesting user doesn't own the object's tenant.

    Admins are allowed to access the full scope of their clinic chain
    (their own clinic plus every clinic in the same TenantNetwork).
    Superadmin is always blocked here because this is used on PHI objects.
    """
    if user.role == "superadmin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)
    # PHI records without an owning clinic must never become globally visible.
    if obj_tenant_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access denied: record has no clinic")
    scoped = tenant_scope_ids(user, db)
    if obj_tenant_id not in scoped:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access denied: wrong clinic")


def tenant_scope_ids(user, db) -> set[int]:
    """
    Tenant ids the user may access.

    Rules:
    - Users without a tenant (e.g. unassigned patients) have an empty scope.
    - Admin users may access their whole clinic chain: their own clinic plus
      every active clinic that shares the same TenantNetwork.
    - Every other role is strictly scoped to their own clinic.
    """
    if not user or not getattr(user, "tenant_id", None):
        return set()
    if db is None:
        return {user.tenant_id}
    from app.models import Tenant
    my_tenant = db.get(Tenant, user.tenant_id)
    # A suspended or deleted home clinic must not retain even same-clinic access.
    if not my_tenant or my_tenant.status != "active":
        return set()
    ids = {user.tenant_id}
    if user.role == "admin" and my_tenant.network_id:
        # Query scalar IDs, not SQLAlchemy Row objects; the scope is later
        # compared as integers and passed to SQL IN clauses.
        network_ids = (
            db.query(Tenant.id)
            .filter(
                Tenant.network_id == my_tenant.network_id,
                Tenant.status == "active",
            )
            .all()
        )
        ids.update(row[0] for row in network_ids)
    return ids


def scoped(query, model, user, db=None, *, allow_superadmin: bool = False):
    """
    Filter a SQLAlchemy query by the user's tenant scope.

    If allow_superadmin=True, superadmin bypasses the filter (use only for
    non-PHI platform-level endpoints like stats).
    """
    if user.role == "superadmin":
        if allow_superadmin:
            return query
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)
    ids = tenant_scope_ids(user, db)
    if not ids:
        return query.filter(sa_false())
    return query.filter(model.tenant_id.in_(ids))


def scoped_via_user(query, user_model, user, db=None, *, allow_superadmin: bool = False):
    """Filter query through a User join when the model lacks its own tenant_id."""
    if user.role == "superadmin":
        if allow_superadmin:
            return query
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHI_MSG)
    ids = tenant_scope_ids(user, db)
    if not ids:
        return query.filter(sa_false())
    return query.filter(user_model.tenant_id.in_(ids))


def check_network_access(user, target_tenant_id: int, db) -> bool:
    """
    Returns True if the user is allowed to access target_tenant_id.
    This is True when:
      - user.tenant_id == target_tenant_id (same clinic), OR
      - both clinics share the same network_id (admin owns a network of clinics)
    Superadmin can NEVER access PHI data through network access.
    """
    if not user or user.role == "superadmin":
        return False  # superadmin cannot access PHI even through network
    if not user.tenant_id or not target_tenant_id:
        return False
    from app.models import Tenant
    my_tenant = db.get(Tenant, user.tenant_id)
    target_tenant = db.get(Tenant, target_tenant_id)
    if (
        not my_tenant or not target_tenant
        or my_tenant.status != "active"
        or target_tenant.status != "active"
    ):
        return False
    if user.tenant_id == target_tenant_id:
        return True
    # Only clinic admins may cross active clinic boundaries within their network.
    if user.role != "admin":
        return False
    if my_tenant.network_id and my_tenant.network_id == target_tenant.network_id:
        return True
    return False


def assert_location_tenant(db, location_id: int | None, tenant_id: int | None) -> None:
    """Reject a location that is not owned by the same clinic as its resource."""
    if location_id is None:
        return
    if tenant_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Resource has no owning clinic")
    from app.models import Location
    exists = db.query(Location.id).filter(
        Location.id == location_id,
        Location.tenant_id == tenant_id,
    ).first()
    if not exists:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Location does not belong to this clinic")
